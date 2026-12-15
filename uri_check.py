import re
from pathlib import Path
import mysql.connector

# 1. Configuration
USER_TYPE = 3  # 1 = Admin, 2 = mpos, 3 = super admin
PROJECT_ROOT = Path(r"C:\Users\ccs\Desktop\multipal qR sacner\cmart_v1")
OUTPUT_SQL_FILE = Path(r"output\browser_screen_access_insert.sql")

EXECUTE_IN_MYSQL = True
INCLUDE_API_ROUTES_IN_SCREEN_ACCESS = True
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "6081",
    "database": "cmart",
}

DEFAULT_ALLOWED_BY_KEY = {
    "AddScreen": 0,
    "API_SCREEN_ACCESS": 0,
    "SaleProduct": 0,
    "API_SCAN_RELAY_PENDING": 0,
    "API_SCAN_RELAY_LATEST": 0,
    "API_SCAN_RELAY": 0,
    "API_SALES": 0,
}

DEFAULT_ALLOWED_BY_KEY_FOR_MPOS = {
    "Home": 1,
    "SaleProduct": 1,
    "SaleDetails": 1,
    "API_AUTH_LOGIN": 1,
    "API_AUTH_SESSION": 1,
    "API_AUTH_LOGOUT": 1,
    "API_SALES": 1,
    "API_SCAN_RELAY_PENDING": 1,
    "API_SCAN_RELAY": 1,
    "/api/scan-relay/latest": 1,
}

DEFAULT_ALLOWED_BY_KEY_SUPER_ADMIN = {
    "AddScreen": 1,
    "API_SCREEN_ACCESS": 1,
    "API_AUTH_LOGIN": 1,
    "API_AUTH_SESSION": 1,
    "API_AUTH_LOGOUT": 1,
}


def sql_escape(val: str) -> str:
    return val.replace("\\", "\\\\").replace("'", "''")


def to_screen_key(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
    return cleaned[:95] if cleaned else "Screen"


def humanize_label(raw: str) -> str:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", raw)
    spaced = re.sub(r"[_-]+", " ", spaced).strip()
    return spaced if spaced else "Home"


def normalize_api_prefix(api_path: str) -> str:
    if not api_path or api_path == "NULL":
        return "NULL"
    parts = [p for p in api_path.strip().split("/") if p]
    if len(parts) >= 2 and parts[0] == "api":
        return f"/{parts[0]}/{parts[1]}"
    return api_path


def discover_project_routing_rules(root: Path) -> tuple[dict[str, str], dict[str, tuple[str, str]], set[str]]:
    """
    Dynamically builds:
      1. canonical_uri_map  (from Handler.java return views & welcome.js route aliases)
      2. canonical_key_map  (from welcome.html nav links, welcome.js openPage, and HTML <title>)
      3. ignored_uris       (legacy *2.html pages & unlinked internal templates)
    """
    canonical_uri_map: dict[str, str] = {}
    canonical_key_map: dict[str, tuple[str, str]] = {}
    ignored_uris: set[str] = set()

    api_routes_file = root / "src" / "main" / "java" / "com" / "coe" / "controller" / "ApiRoutes.java"
    handler_file = root / "src" / "main" / "java" / "com" / "coe" / "controller" / "Handler.java"
    templates_dir = root / "src" / "main" / "resources" / "templates"
    static_dir = root / "src" / "main" / "resources" / "static"
    js_dir = static_dir / "js"

    # A. Read ApiRoutes constants (ROUTE_NAME -> "/path")
    route_const_to_uri: dict[str, str] = {}
    workspace_uris: set[str] = set()
    if api_routes_file.exists():
        api_text = api_routes_file.read_text(encoding="utf-8", errors="ignore")
        for const_name, uri_val in re.findall(
                r'public\s+static\s+final\s+String\s+(ROUTE_[A-Z0-9_]+)\s*=\s*"([^"]+)"',
                api_text,
        ):
            route_const_to_uri[const_name] = uri_val

        ws_match = re.search(r"WORKSPACE_PAGES\s*=\s*Set\.of\((.*?)\);", api_text, flags=re.DOTALL)
        if ws_match:
            workspace_uris.update(re.findall(r'"(/[^"]+)"', ws_match.group(1)))

    # B. Group Handler.java GET routes that return the same template view
    if handler_file.exists() and route_const_to_uri:
        h_text = handler_file.read_text(encoding="utf-8", errors="ignore")
        view_to_uris: dict[str, list[str]] = {}
        for if_block, view_name in re.findall(
                r'if\s*\(([^)]*ApiRoutes\.ROUTE_[^)]*)\)\s*\{[^}]*?"([a-zA-Z0-9_-]+)"\s*;',
                h_text,
                flags=re.DOTALL,
        ):
            consts = re.findall(r"ApiRoutes\.(ROUTE_[A-Z0-9_]+)", if_block)
            uris = [route_const_to_uri[c] for c in consts if c in route_const_to_uri]
            if uris:
                view_to_uris.setdefault(view_name, []).extend(uris)

        for view_name, uris in view_to_uris.items():
            # Prefer clean non-root / non-redirect primary URI (e.g. /welcome.html, /qrcode, /get-product)
            primary = next((u for u in uris if u != "/" and not u.endswith(".html")), None) or next(
                (u for u in uris if u != "/"), uris[0]
            )
            if view_name == "welcome" and "/welcome.html" in uris:
                primary = "/welcome.html"
            for u in uris:
                canonical_uri_map[u] = primary

    # C. Extract visible labels & data-page keys from HTML templates (e.g. welcome.html)
    linked_html_names: set[str] = set()
    page_key_to_label: dict[str, str] = {}
    if templates_dir.exists():
        for html_file in sorted(templates_dir.glob("*.html")):
            html_text = html_file.read_text(encoding="utf-8", errors="ignore")
            for href in re.findall(r'href=["\'](/[^"\'#?]+\.html)["\']', html_text):
                linked_html_names.add(href)
            for dp_key, dp_label in re.findall(
                    r'data-page=["\']([A-Za-z0-9_-]+)["\'][^>]*>([^<]+)<',
                    html_text,
            ):
                clean_lbl = re.sub(r"\s+", " ", dp_label).strip()
                if clean_lbl:
                    page_key_to_label[dp_key] = clean_lbl

    # D. Parse welcome.js to link #PageKey <-> /route URI and extract labels
    welcome_js = js_dir / "welcome.js"
    if welcome_js.exists():
        w_text = welcome_js.read_text(encoding="utf-8", errors="ignore")

        # Match conditions like: hashKey === "Supplier" || pathName === "/suppliers" ... openPage("Supplier")
        for cond_block, target_key in re.findall(
                r'if\s*\(([^)]+(?:hashKey|pathName)[^)]+)\)\s*\{\s*(?:await\s+)?openPage\(\s*["\']([A-Za-z0-9_-]+)["\']\s*\)',
                w_text,
        ):
            paths = re.findall(r'["\'](/[a-z0-9_.-]+)["\']', cond_block)
            if paths:
                # Pick primary route URI (prefer extensionless route like /qrcode, /suppliers, /get-product)
                canon = next((p for p in paths if not p.endswith(".html")), paths[0])
                canon = canonical_uri_map.get(canon, canon)
                canonical_uri_map[f"#{target_key}"] = canon
                for p in paths:
                    canonical_uri_map[p] = canon
                label = page_key_to_label.get(target_key, humanize_label(target_key))
                canonical_key_map[canon] = (target_key, label)

        # Match JS-injected menu items like: dataset.page = "AddScreen"; addScreenLink.textContent = "add screen";
        for var_name, dp_val in re.findall(r'(\w+)\.dataset\.page\s*=\s*["\']([A-Za-z0-9_-]+)["\']', w_text):
            lbl_m = re.search(rf'{re.escape(var_name)}\.textContent\s*=\s*["\']([^"\']+)["\']', w_text)
            if lbl_m:
                page_key_to_label[dp_val] = lbl_m.group(1).strip()

    # E. Auto-normalize Workspace pages & detect legacy *2.html / unlinked internal templates
    for ws_uri in sorted(workspace_uris):
        stem = ws_uri.lstrip("/").replace(".html", "")
        if ws_uri == "/workspace.html":
            ignored_uris.add(ws_uri)
            continue
        if stem.endswith("2") and USER_TYPE != 1:
            ignored_uris.add(ws_uri)
            ignored_uris.add(f"#{stem}")
            continue

        # Collapse /Supplier.html -> /suppliers if already mapped, otherwise #Supplier -> /Supplier.html
        if ws_uri in canonical_uri_map:
            target_uri = canonical_uri_map[ws_uri]
            canonical_uri_map[f"#{stem}"] = target_uri
        else:
            canonical_uri_map[f"#{stem}"] = ws_uri
            if ws_uri not in canonical_key_map:
                canonical_key_map[ws_uri] = (stem, page_key_to_label.get(stem, humanize_label(stem)))

    # Ignore unlinked internal templates (like login.html, print-sheet.html, index.html)
    all_route_targets = set(canonical_uri_map.values()) | workspace_uris
    if templates_dir.exists():
        for html_file in templates_dir.glob("*.html"):
            h_uri = "/" + html_file.name
            if h_uri not in all_route_targets and h_uri not in linked_html_names:
                ignored_uris.add(h_uri)

    # Ensure root / and /welcome.html map cleanly to Home
    if "/welcome.html" in all_route_targets:
        canonical_uri_map.setdefault("/", "/welcome.html")
        canonical_key_map.setdefault("/welcome.html", ("Home", "Home"))

    for pk, lbl in page_key_to_label.items():
        hash_uri = canonical_uri_map.get(f"#{pk}", f"#{pk}")
        canonical_key_map.setdefault(hash_uri, (pk, lbl))

    return canonical_uri_map, canonical_key_map, ignored_uris


def extract_api_map_from_project(root: Path) -> dict[str, str]:
    api_by_token: dict[str, str] = {
        "home": "/api/auth",
        "welcome": "/api/auth",
    }

    js_dir = root / "src" / "main" / "resources" / "static" / "js"
    if js_dir.exists():
        for js_file in sorted(js_dir.glob("*.js")):
            if js_file.name in {"welcome.js", "cmart-api.js", "login.js"}:
                continue
            text = js_file.read_text(encoding="utf-8", errors="ignore")

            for m in re.finditer(r'["\']([A-Za-z0-9_-]+)["\']', text):
                token = m.group(1)
                window_slice = text[m.end(): m.end() + 450]
                api_m = re.search(r'["\'](/api/[a-z0-9-]+)', window_slice)
                if api_m and token.lower() not in api_by_token:
                    api_by_token[token.lower()] = normalize_api_prefix(api_m.group(1))

            apis_in_file = re.findall(r'["\'](/api/[a-z0-9-]+)', text)
            if apis_in_file:
                primary_api = normalize_api_prefix(apis_in_file[0])
                stem = js_file.stem.replace("cmart-", "").replace("-", "").lower()
                api_by_token.setdefault(stem, primary_api)
                if stem == "screenaccess":
                    api_by_token["addscreen"] = primary_api
                elif stem == "billing":
                    api_by_token["saleproduct"] = primary_api
                    api_by_token["getproduct"] = primary_api
                elif stem == "barcode":
                    api_by_token["qrcode"] = primary_api

    api_routes_file = root / "src" / "main" / "java" / "com" / "coe" / "controller" / "ApiRoutes.java"
    if api_routes_file.exists():
        java_text = api_routes_file.read_text(encoding="utf-8", errors="ignore")
        for api_path in re.findall(r'"(/api/[A-Za-z0-9_/-]+)"', java_text):
            norm_api = normalize_api_prefix(api_path)
            slug = norm_api.split("/")[-1].replace("-", "").lower()
            api_by_token.setdefault(slug, norm_api)
            if slug.endswith("ies"):
                api_by_token.setdefault(slug[:-3] + "y", norm_api)
            elif slug.endswith("es"):
                api_by_token.setdefault(slug[:-2], norm_api)
            elif slug.endswith("s"):
                api_by_token.setdefault(slug[:-1], norm_api)

    return api_by_token


def resolve_api_for_screen(uri: str, screen_key: str, api_map: dict[str, str]) -> str:
    if uri.startswith("/api/"):
        return normalize_api_prefix(uri)

    candidates = [
        screen_key.lower(),
        screen_key.replace("_", "").lower(),
        uri.lstrip("/#").replace(".html", "").replace("-", "").lower(),
    ]
    for cand in candidates:
        if cand in api_map:
            return api_map[cand]
    for cand in candidates:
        for tok, api_pre in api_map.items():
            if len(tok) >= 4 and (tok in cand or cand in tok):
                return api_pre
    return "NULL"


def build_dynamic_screen_meta(root: Path) -> dict:
    dynamic_meta = {}
    js_dir = root / "src" / "main" / "resources" / "static" / "js"
    api_routes_file = root / "src" / "main" / "java" / "com" / "coe" / "controller" / "ApiRoutes.java"

    canonical_uri_map, canonical_key_map, ignored_uris = discover_project_routing_rules(root)
    api_map = extract_api_map_from_project(root)

    def register(raw_uri: str, raw_key: str = "", raw_name: str = "", allow_api_uri: bool = False):
        uri = raw_uri.strip()
        if not uri or uri in ignored_uris:
            return
        if uri.startswith(("/src", "/com", "/css/", "/js/", "/images/")) or "*" in uri:
            return
        if uri.startswith("/api/") and not allow_api_uri:
            return

        canon_uri = canonical_uri_map.get(uri, uri)
        if canon_uri in ignored_uris:
            return

        if canon_uri in canonical_key_map:
            key, name = canonical_key_map[canon_uri]
        else:
            base_token = canon_uri.lstrip("/#")
            if base_token.endswith(".html"):
                base_token = base_token[:-5]
            key = to_screen_key(raw_key or base_token or "Home")
            name = (raw_name or humanize_label(base_token or key))[:145]

        resolved_api = resolve_api_for_screen(canon_uri, key, api_map)
        resolved_allowed = 0
        if USER_TYPE == 1:
            resolved_allowed = DEFAULT_ALLOWED_BY_KEY.get(key, 1)
        elif USER_TYPE == 2:
            resolved_allowed = DEFAULT_ALLOWED_BY_KEY_FOR_MPOS.get(key, 0)
        elif USER_TYPE == 3:
            resolved_allowed = DEFAULT_ALLOWED_BY_KEY_SUPER_ADMIN.get(key, 0)

        if canon_uri not in dynamic_meta:
            dynamic_meta[canon_uri] = (key, name, resolved_api, resolved_allowed)

    # 1. Discover page routes, WORKSPACE_PAGES, and API_* routes from ApiRoutes.java
    if api_routes_file.exists():
        java_text = api_routes_file.read_text(encoding="utf-8", errors="ignore")
        for _, route_uri in re.findall(
                r'public\s+static\s+final\s+String\s+(ROUTE_[A-Z0-9_]+)\s*=\s*"([^"]+)"',
                java_text,
        ):
            register(route_uri)

        ws_match = re.search(r"WORKSPACE_PAGES\s*=\s*Set\.of\((.*?)\);", java_text, flags=re.DOTALL)
        if ws_match:
            for page_uri in re.findall(r'"(/[^"]+)"', ws_match.group(1)):
                register(page_uri)

        if INCLUDE_API_ROUTES_IN_SCREEN_ACCESS:
            for api_const, api_uri in re.findall(
                    r'public\s+static\s+final\s+String\s+(API_[A-Z0-9_]+)\s*=\s*"(/api/[^"]+)"',
                    java_text,
            ):
                register(
                    api_uri,
                    raw_key=api_const,
                    raw_name=humanize_label(api_const),
                    allow_api_uri=True,
                )

    # 2. Discover HTML templates & static pages
    for folder in [
        root / "src" / "main" / "resources" / "templates",
        root / "src" / "main" / "resources" / "static",
    ]:
        if folder.exists():
            for html_file in sorted(folder.rglob("*.html")):
                register("/" + html_file.name, raw_key=html_file.stem, raw_name=humanize_label(html_file.stem))

    # 3. Discover frontend JS screens (page: '...', data-page='...', openPage('...'))
    if js_dir.exists():
        for js_file in sorted(js_dir.glob("*.js")):
            js_text = js_file.read_text(encoding="utf-8", errors="ignore")

            for page_key in re.findall(r'page\s*:\s*["\']([A-Za-z0-9_-]+)["\']', js_text):
                register(f"#{page_key}", raw_key=page_key, raw_name=humanize_label(page_key))

            for data_page in re.findall(r'data-page=["\']([A-Za-z0-9_-]+)["\']', js_text):
                register(f"#{data_page}", raw_key=data_page, raw_name=humanize_label(data_page))

            for open_key in re.findall(r'openPage\(\s*["\']([A-Za-z0-9_-]+)["\']\s*\)', js_text):
                register(f"#{open_key}", raw_key=open_key, raw_name=humanize_label(open_key))

    return dynamic_meta


def discover_browser_screens(screen_meta: dict) -> list:
    screens = []
    seen_uris = set()
    seen_keys = set()

    for uri, (s_key, s_name, api_pre, allowed) in screen_meta.items():
        if uri in seen_uris or s_key in seen_keys:
            continue
        seen_uris.add(uri)
        seen_keys.add(s_key)

        screens.append({
            "user_type": USER_TYPE,
            "screen_key": s_key,
            "screen_name": s_name,
            "screen_uri": uri,
            "api_prefix": f"'{sql_escape(api_pre)}'" if api_pre and api_pre != "NULL" else "NULL",
            "is_allowed": allowed,
        })

    return screens


def fetch_existing_for_user_type(user_type: int) -> tuple[set, set]:
    if not EXECUTE_IN_MYSQL:
        return set(), set()
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT screen_uri, screen_key FROM screen_access WHERE user_type = %s",
            (user_type,),
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        return {r[0] for r in rows if r and r[0]}, {r[1] for r in rows if r and r[1]}
    except Exception as ex:
        print(f"[WARN] Could not query MySQL ({ex}); generating SQL for all discovered browser screens.")
        return set(), set()


def build_insert_sql(screens: list, existing_uris: set, existing_keys: set) -> str:
    missing = [
        s for s in screens
        if s["screen_uri"] not in existing_uris and s["screen_key"] not in existing_keys
    ]
    if not missing:
        return f"-- All routes and browser screens are already inserted in screen_access for user_type = {USER_TYPE}.\n"

    rows_sql = [
        f"  ({s['user_type']}, '{sql_escape(s['screen_key'])}', '{sql_escape(s['screen_name'])}', "
        f"'{sql_escape(s['screen_uri'])}', {s['api_prefix']}, {s['is_allowed']})"
        for s in missing
    ]

    return (
            f"USE {DB_CONFIG['database']};\n\n"
            f"INSERT INTO `screen_access` (`user_type`, `screen_key`, `screen_name`, `screen_uri`, `api_prefix`, `is_allowed`)\n"
            "VALUES\n"
            + ",\n".join(rows_sql)
            + "\nON DUPLICATE KEY UPDATE\n"
              "  `screen_name` = VALUES(`screen_name`),\n"
              "  `screen_uri` = VALUES(`screen_uri`),\n"
              "  `api_prefix` = VALUES(`api_prefix`),\n"
              "  `is_allowed` = VALUES(`is_allowed`);\n"
    )


def execute_sql_in_mysql(sql_text: str):
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        for stmt in sql_text.split(";"):
            clean = stmt.strip()
            print(clean)
            if clean and not clean.startswith("--"):
                cursor.execute(clean)
                print("run")
                print(clean)
        conn.commit()
        cursor.close()
        conn.close()
        print(
            f"[SUCCESS] Missing entries inserted into {DB_CONFIG['database']}.screen_access "
            f"for user_type = {USER_TYPE}."
        )
    except Exception as ex:
        print(f"[ERROR] MySQL insert failed: {ex}")


def main():
    if not PROJECT_ROOT.exists():
        raise FileNotFoundError(f"Project path not found: {PROJECT_ROOT}")

    screen_meta = build_dynamic_screen_meta(PROJECT_ROOT)
    screens = discover_browser_screens(screen_meta)
    existing_uris, existing_keys = fetch_existing_for_user_type(USER_TYPE)
    sql_text = build_insert_sql(screens, existing_uris, existing_keys)

    OUTPUT_SQL_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SQL_FILE.write_text(sql_text, encoding="utf-8")
    # print(f"Dynamic entries (screens + APIs) : {len(screens)}")
    # print(f"SQL output file                  : {OUTPUT_SQL_FILE}\n")
    # print(sql_text)

    if EXECUTE_IN_MYSQL:
        execute_sql_in_mysql(sql_text)


if __name__ == "__main__":
    main()

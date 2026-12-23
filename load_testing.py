import base64
import hashlib
import json
import logging
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import requests
from requests.adapters import HTTPAdapter

# =====================================================================
# PYCHARM SINGLE-FILE CONTROL (No env vars / no CLI args needed)
# Change RUN_MODE = "smoke" (1 Admin + 1 MPOS) -> "full" (10 + 1000)
# =====================================================================
RUN_MODE = "smoke"  # "smoke" | "full" | "custom"

PRESETS: dict[str, dict[str, Any]] = {
    "smoke": {
        "base_url": "http://localhost:8081",
        "admin_workers": 1,
        "mpos_workers": 1,
        "max_threads": 4,
        "active_users": 2,
        "seed_scale": 0.01,
        "timeout": 30.0,
        "admin_user": "aj123@gmail.com",
        "admin_pass": "1",
        "run_tag": "smoke",
        "max_body_log_chars": 4000,
        "console_body_limit": 500,
        "console_show_body": True,
        "allow_404": False,
    },
    "full": {
        "base_url": "http://localhost:8081",
        "admin_workers": 10,
        "mpos_workers": 1000,
        "max_threads": 128,
        "active_users": 128,
        "seed_scale": 1.0,
        "timeout": 30.0,
        "admin_user": "aj123@gmail.com",
        "admin_pass": "1",
        "run_tag": datetime.now().strftime("%Y%m%d_%H%M%S"),
        "max_body_log_chars": 4000,
        "console_body_limit": 500,
        "console_show_body": True,
        "allow_404": False,
    },
}

CUSTOM_CONFIG: dict[str, Any] = {
    "base_url": "http://localhost:8081",
    "admin_workers": 1,
    "mpos_workers": 1,
    "max_threads": 4,
    "active_users": 2,
    "seed_scale": 0.01,
    "timeout": 30.0,
    "admin_user": "aj123@gmail.com",
    "admin_pass": "1",
    "run_tag": "custom",
    "max_body_log_chars": 4000,
    "console_body_limit": 500,
    "console_show_body": True,
    "allow_404": False,
}

CFG: dict[str, Any] = CUSTOM_CONFIG if RUN_MODE == "custom" else PRESETS[RUN_MODE]

BASE_URL = str(CFG["base_url"]).rstrip("/")
ADMIN_WORKERS = int(CFG["admin_workers"])
MPOS_WORKERS = int(CFG["mpos_workers"])
MAX_THREADS = int(CFG["max_threads"])
ACTIVE_USERS = int(CFG["active_users"])
SEED_SCALE = float(CFG["seed_scale"])
REQUEST_TIMEOUT = float(CFG["timeout"])
ADMIN_USER = str(CFG["admin_user"])
ADMIN_PASS = str(CFG["admin_pass"])
RUN_TAG = str(CFG["run_tag"])
MAX_BODY_LOG_CHARS = int(CFG["max_body_log_chars"])
CONSOLE_BODY_LIMIT = int(CFG["console_body_limit"])
CONSOLE_SHOW_BODY = bool(CFG["console_show_body"])
ALLOW_404 = bool(CFG["allow_404"])
LOG_FILE = f"load_testing_{RUN_MODE}_{RUN_TAG}.log"

ROUTES = {
    "auth_login": "/api/auth/login",
    "auth_session": "/api/auth/session",
    "auth_logout": "/api/auth/logout",
    "categories": "/api/categories",
    "locations": "/api/locations",
    "brands": "/api/brands",
    "suppliers": "/api/suppliers",
    "products": "/api/products",
    "products_search": "/api/products/search",
    "users": "/api/users",
    "usertypes": "/api/usertypes",
    "inventory_products": "/api/inventory-products",
    "inventory_batch": "/api/inventory-products/batch",
    "inventory_scan_prefix": "/api/inventory-products/scan/",
    "sales": "/api/sales",
    "profit_loss": "/api/profit-loss",
    "stock": "/api/stock",
    "batches": "/api/batches",
    "batches_last": "/api/batches/last",
    "batches_search": "/api/batches/search",
    "scan_relay": "/api/scan-relay",
    "scan_relay_latest": "/api/scan-relay/latest",
    "scan_relay_pending": "/api/scan-relay/pending",
    "screen_access": "/api/screen-access",
    "sale_product_init": "/api/sale/product/init",
    "sale_product_search": "/api/sale/product/search",
    "sale_product_prefix": "/api/sale/product/",
    "sale_batch_prefix": "/api/sale/batch/",
    "sale_brand_init": "/api/sale/brand/init",
    "sale_brand_search": "/api/sale/brand/search",
    "sale_brand_prefix": "/api/sale/brand/",
    "sale_brand_batch_prefix": "/api/sale/brand/batch/",
    "sale_category_init": "/api/sale/category/init",
    "sale_category_search": "/api/sale/category/search",
    "sale_category_prefix": "/api/sale/category/",
    "sale_category_batch_prefix": "/api/sale/category/batch/",
    "sale_supplier_init": "/api/sale/supplier/init",
    "sale_supplier_search": "/api/sale/supplier/search",
    "sale_supplier_prefix": "/api/sale/supplier/",
    "sale_supplier_batch_prefix": "/api/sale/supplier/batch/",
    "sale_username_init": "/api/sale/username/init",
    "sale_username_search": "/api/sale/username/search",
    "sale_username_prefix": "/api/sale/username/",
    "sale_username_batch_prefix": "/api/sale/username/batch/",
    "sale_location_init": "/api/sale/location/init",
    "sale_location_search": "/api/sale/location/search",
    "sale_location_prefix": "/api/sale/location/",
    "sale_location_batch_prefix": "/api/sale/location/batch/",
}

STOP_EVENT = threading.Event()
STOP_LOCK = threading.Lock()
ACTIVE_USER_SEM = threading.Semaphore(max(1, ACTIVE_USERS))
FIRST_FAILURE: str | None = None
HTML_SNIFF_RE = re.compile(r"^\s*(?:<!doctype\s+html|<html[\s>]|<head[\s>]|<body[\s>])", re.IGNORECASE)
TINY_PNG_B64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde").decode("ascii")


class LoadTestAbortError(RuntimeError):
    pass


def trigger_stop(reason: str) -> None:
    global FIRST_FAILURE
    with STOP_LOCK:
        if not STOP_EVENT.is_set():
            FIRST_FAILURE = reason
            STOP_EVENT.set()


def setup_loggers(log_path: str) -> tuple[logging.Logger, logging.Logger]:
    fmt = logging.Formatter(
        "%(asctime)s.%(msecs)03d [%(threadName)s] %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_logger = logging.getLogger("cmart_console")
    console_logger.setLevel(logging.INFO)
    console_logger.handlers.clear()
    console_logger.propagate = False
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    console_logger.addHandler(ch)

    file_logger = logging.getLogger("cmart_file")
    file_logger.setLevel(logging.INFO)
    file_logger.handlers.clear()
    file_logger.propagate = False
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    file_logger.addHandler(fh)
    return console_logger, file_logger


CONSOLE_LOG, FILE_LOG = setup_loggers(LOG_FILE)


def log_both(level: int, msg: str, *args: Any) -> None:
    formatted = msg % args if args else msg
    CONSOLE_LOG.log(level, formatted)
    FILE_LOG.log(level, formatted)


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[:limit]}...<truncated {len(text) - limit} chars>"


def _format_req_json(json_body: Any, limit: int) -> str:
    if json_body is None:
        return "{}"
    try:
        return _truncate(json.dumps(json_body, ensure_ascii=False), limit)
    except Exception:
        return "{}"


def _is_html_response(content_type: str, raw_body: str) -> bool:
    ct = (content_type or "").lower()
    if "text/html" in ct or "application/xhtml+xml" in ct:
        return True
    return bool(raw_body and HTML_SNIFF_RE.match(raw_body[:256]))


def _extract_res_json(content_type: str, raw_body: str, limit: int) -> tuple[str, Any, bool]:
    if not raw_body:
        return "{}", {}, False
    if _is_html_response(content_type, raw_body):
        return 'response = "html"', {}, True
    try:
        parsed = json.loads(raw_body)
        return _truncate(json.dumps(parsed, ensure_ascii=False), limit), parsed, False
    except Exception:
        return "<NON-JSON omitted>", raw_body, False


@dataclass
class MetricBucket:
    ok: int = 0
    fail: int = 0
    latencies_ms: list[float] = field(default_factory=list)


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, MetricBucket] = {}

    def record(self, key: str, success: bool, elapsed_ms: float) -> None:
        with self._lock:
            b = self._buckets.setdefault(key, MetricBucket())
            if success:
                b.ok += 1
            else:
                b.fail += 1
            b.latencies_ms.append(elapsed_ms)

    def dump_summary(self) -> None:
        with self._lock:
            log_both(logging.INFO, "=== FINAL API COVERAGE & LOAD SUMMARY ===")
            for key in sorted(self._buckets.keys()):
                b = self._buckets[key]
                if not b.latencies_ms:
                    continue
                s = sorted(b.latencies_ms)
                avg = sum(s) / len(s)
                p50 = s[len(s) // 2]
                p95 = s[min(len(s) - 1, int(len(s) * 0.95))]
                log_both(
                    logging.INFO,
                    "  %-28s ok=%5d fail=%5d avg=%7.1fms p50=%7.1fms p95=%7.1fms",
                    key, b.ok, b.fail, avg, p50, p95,
                )


METRICS = MetricsRegistry()


class ThreadApiClient:
    def __init__(self, actor_name: str, pool_size: int = 16) -> None:
        self.actor_name = actor_name
        self.session = requests.Session()
        adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.session_token: str | None = None

    def call(
        self,
        metric_key: str,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        allow_404: bool | None = None,
    ) -> tuple[int, Any]:
        if STOP_EVENT.is_set():
            raise LoadTestAbortError(f"Aborted before request: {FIRST_FAILURE}")
        allow_404_flag = ALLOW_404 if allow_404 is None else allow_404

        headers = {"Accept": "application/json"}
        if self.session_token:
            headers["X-Session-Token"] = self.session_token
            headers["Authorization"] = f"Bearer {self.session_token}"

        url = f"{BASE_URL}{path}"
        req_json_full = _format_req_json(json_body, MAX_BODY_LOG_CHARS)
        req_json_console = _format_req_json(json_body, CONSOLE_BODY_LIMIT)

        t0 = time.perf_counter()
        try:
            resp = self.session.request(
                method, url, json=json_body, params=params, headers=headers, timeout=REQUEST_TIMEOUT
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            raw = resp.text or ""
            ct = resp.headers.get("Content-Type", "")
            res_body_full, parsed, is_html = _extract_res_json(ct, raw, MAX_BODY_LOG_CHARS)
            res_body_console, _, _ = _extract_res_json(ct, raw, CONSOLE_BODY_LIMIT)

            if is_html:
                FILE_LOG.info('%s %s %s status=%s (%.1fms) | %s', self.actor_name, method, path, resp.status_code, elapsed_ms, res_body_full)
            else:
                FILE_LOG.info("%s %s %s status=%s (%.1fms) | REQ_JSON=%s | RES_JSON=%s", self.actor_name, method, path, resp.status_code, elapsed_ms, req_json_full, res_body_full)

            ok = (200 <= resp.status_code < 300) or (allow_404_flag and resp.status_code in (404, 405))
            METRICS.record(metric_key, ok, elapsed_ms)

            if not ok:
                reason = f"{self.actor_name} {method} {path} returned HTTP {resp.status_code}"
                trigger_stop(reason)
                if is_html:
                    log_both(logging.ERROR, 'STOPPING: %s | %s', reason, res_body_console)
                else:
                    log_both(logging.ERROR, "STOPPING: %s | REQ_JSON=%s | RES_JSON=%s", reason, req_json_console, res_body_console)
                raise LoadTestAbortError(reason)

            if is_html:
                CONSOLE_LOG.info('%s %s %s status=%s (%.1fms) | %s', self.actor_name, method, path, resp.status_code, elapsed_ms, res_body_console)
            elif CONSOLE_SHOW_BODY:
                CONSOLE_LOG.info("%s %s %s status=%s (%.1fms) | REQ_JSON=%s | RES_JSON=%s", self.actor_name, method, path, resp.status_code, elapsed_ms, req_json_console, res_body_console)
            else:
                CONSOLE_LOG.info("%s %s %s status=%s (%.1fms)", self.actor_name, method, path, resp.status_code, elapsed_ms)
            return resp.status_code, parsed
        except LoadTestAbortError:
            raise
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            METRICS.record(metric_key, False, elapsed_ms)
            reason = f"{self.actor_name} {method} {path} exception: {exc}"
            trigger_stop(reason)
            FILE_LOG.error("%s %s %s ERROR (%.1fms) | REQ_JSON=%s | ERR=%s", self.actor_name, method, path, elapsed_ms, req_json_full, exc)
            log_both(logging.ERROR, "STOPPING: %s | REQ_JSON=%s", reason, req_json_console)
            raise LoadTestAbortError(reason) from exc

    def login(self, email_or_user: str, password: str) -> None:
        status, body = self.call(
            "auth_login",
            "POST",
            ROUTES["auth_login"],
            json_body={"emailId": email_or_user, "password": password},
        )
        cookie_tok = self.session.cookies.get("SESSION_TOKEN")
        hdr_tok = None
        body_tok = None
        if isinstance(body, dict):
            body_tok = body.get("sessionToken") or body.get("token") or body.get("accessToken") or body.get("jwt")
        tok = cookie_tok or hdr_tok or body_tok
        if tok:
            self.session_token = str(tok)
            self.session.cookies.set("SESSION_TOKEN", self.session_token, path="/")
        if not (200 <= status < 300):
            raise LoadTestAbortError(f"Login failed for {email_or_user}: status={status}")

    def logout(self) -> None:
        if STOP_EVENT.is_set():
            return
        try:
            self.call("auth_logout", "POST", ROUTES["auth_logout"], allow_404=True)
        except LoadTestAbortError:
            pass

    def close(self) -> None:
        self.session.close()


def extract_id(payload: Any, *keys: str) -> int | None:
    if isinstance(payload, dict):
        for container in ("data", "result", "body"):
            if isinstance(payload.get(container), dict):
                found = extract_id(payload[container], *keys)
                if found is not None:
                    return found
        for k in keys:
            if payload.get(k) is not None:
                try:
                    return int(payload[k])
                except (TypeError, ValueError):
                    return None
    return None


def scaled_count(full_count: int, minimum: int = 1) -> int:
    return max(minimum, int(round(full_count * SEED_SCALE)))


def run_batch_fail_fast(label: str, tasks: list[tuple[str, Any]]) -> list[Any]:
    if STOP_EVENT.is_set():
        raise LoadTestAbortError(f"Aborted before [{label}]: {FIRST_FAILURE}")
    log_both(logging.INFO, "Batch [%s] tasks=%d max_threads=%d", label, len(tasks), MAX_THREADS)
    results: list[Any] = [None] * len(tasks)
    pending = set()
    with ThreadPoolExecutor(max_workers=MAX_THREADS) as ex:
        future_to_idx = {}
        for idx, (t_name, fn) in enumerate(tasks):
            if STOP_EVENT.is_set():
                break

            def wrapped(name=t_name, target=fn):
                threading.current_thread().name = name
                return target()

            fut = ex.submit(wrapped)
            pending.add(fut)
            future_to_idx[fut] = idx

        done = 0
        while pending:
            done_set, pending = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done_set:
                idx = future_to_idx[fut]
                done += 1
                try:
                    results[idx] = fut.result()
                except Exception as exc:
                    trigger_stop(f"[{label}] task {idx} failed: {exc}")
                    for rem in pending:
                        rem.cancel()
                    raise LoadTestAbortError(FIRST_FAILURE or str(exc)) from exc
                if STOP_EVENT.is_set():
                    for rem in pending:
                        rem.cancel()
                    raise LoadTestAbortError(FIRST_FAILURE or "Stopped")
    return results


def exercise_all_sale_report_apis(client: ThreadApiClient, prefix_tag: str, sample_id: int = 1, sample_batch: str = "BATCH-00001") -> None:
    report_specs = [
        ("product", ROUTES["sale_product_init"], ROUTES["sale_product_search"], ROUTES["sale_product_prefix"], ROUTES["sale_batch_prefix"]),
        ("brand", ROUTES["sale_brand_init"], ROUTES["sale_brand_search"], ROUTES["sale_brand_prefix"], ROUTES["sale_brand_batch_prefix"]),
        ("category", ROUTES["sale_category_init"], ROUTES["sale_category_search"], ROUTES["sale_category_prefix"], ROUTES["sale_category_batch_prefix"]),
        ("supplier", ROUTES["sale_supplier_init"], ROUTES["sale_supplier_search"], ROUTES["sale_supplier_prefix"], ROUTES["sale_supplier_batch_prefix"]),
        ("username", ROUTES["sale_username_init"], ROUTES["sale_username_search"], ROUTES["sale_username_prefix"], ROUTES["sale_username_batch_prefix"]),
        ("location", ROUTES["sale_location_init"], ROUTES["sale_location_search"], ROUTES["sale_location_prefix"], ROUTES["sale_location_batch_prefix"]),
    ]
    for name, init_url, search_url, ent_prefix, batch_prefix in report_specs:
        client.call(f"{prefix_tag}_sale_{name}_init", "GET", init_url)
        client.call(f"{prefix_tag}_sale_{name}_search", "GET", search_url, params={"status": "Active"})
        client.call(f"{prefix_tag}_sale_{name}_batches", "GET", f"{ent_prefix}{sample_id}/batches")
        client.call(f"{prefix_tag}_sale_{name}_batch_prods", "GET", f"{batch_prefix}{sample_batch}/products")


def admin_user_thread(worker_idx: int, shared: dict[str, Any]) -> None:
    thread_name = f"ADMIN-{worker_idx:02d}"
    threading.current_thread().name = thread_name
    with ACTIVE_USER_SEM:
        if STOP_EVENT.is_set():
            return
        rng = random.Random(1000 + worker_idx)
        client = ThreadApiClient(thread_name, pool_size=8)
        try:
            client.login(ADMIN_USER, ADMIN_PASS)
            client.call("admin_session", "GET", ROUTES["auth_session"])
            client.call("admin_usertypes", "GET", ROUTES["usertypes"])
            client.call("admin_locations_get", "GET", ROUTES["locations"])
            client.call("admin_categories_get", "GET", ROUTES["categories"])
            client.call("admin_brands_get", "GET", ROUTES["brands"])
            client.call("admin_suppliers_get", "GET", ROUTES["suppliers"])
            client.call("admin_products_get", "GET", ROUTES["products"])
            client.call("admin_products_search", "GET", ROUTES["products_search"], params={"type": "qr", "query": "QR"})
            client.call("admin_inventory_get", "GET", ROUTES["inventory_products"])
            client.call("admin_batches_get", "GET", ROUTES["batches"])
            client.call("admin_batches_last", "GET", ROUTES["batches_last"])
            client.call("admin_batches_search", "GET", ROUTES["batches_search"], params={"period": "today"})
            client.call("admin_sales_get", "GET", ROUTES["sales"])
            client.call("admin_profit_loss", "GET", ROUTES["profit_loss"])
            client.call("admin_stock", "GET", ROUTES["stock"])
            client.call("admin_relay_latest", "GET", ROUTES["scan_relay_latest"])
            client.call("admin_relay_pending", "GET", ROUTES["scan_relay_pending"], params={"status": 0})

            batches = shared.get("batches") or []
            batch_id = rng.choice(batches)["batchId"] if batches else "BATCH-00001"
            client.call("admin_batch_products", "GET", f"{ROUTES['batches']}/{batch_id}/products")
            exercise_all_sale_report_apis(client, "admin", sample_id=1, sample_batch=batch_id)
            client.logout()
        finally:
            client.close()


def mpos_user_thread(worker_idx: int, shared: dict[str, Any]) -> None:
    thread_name = f"MPOS-{worker_idx:04d}"
    threading.current_thread().name = thread_name
    with ACTIVE_USER_SEM:
        if STOP_EVENT.is_set():
            return
        rng = random.Random(50000 + worker_idx)
        client = ThreadApiClient(thread_name, pool_size=4)
        try:
            email = f"t2_{RUN_TAG}_{worker_idx:04d}@cmart.local"
            client.login(email, "1")
            client.call("mpos_session", "GET", ROUTES["auth_session"])
            products = shared.get("products") or []
            p = rng.choice(products) if products else {"qrCode": "QR-000001", "productId": 1, "batchId": "BATCH-00001", "productName": "Item", "mrp": 500.0, "saleAmount": 450.0, "purchaseAmount": 350.0}
            client.call("mpos_scan_get", "GET", f"{ROUTES['inventory_scan_prefix']}{p['qrCode']}")
            client.call("mpos_relay_push", "POST", ROUTES["scan_relay"], json_body={"qrCode": p["qrCode"], "userid": worker_idx, "status": 0})
            qty = rng.randint(1, 2)
            total = round(p["saleAmount"] * qty, 2)
            client.call("mpos_sale_create", "POST", ROUTES["sales"], json_body={"items": [{"productId": p["productId"], "batchId": p["batchId"], "qrCode": p["qrCode"], "quantity": qty, "lineTotal": total}]})
            client.logout()
        finally:
            client.close()


def main() -> None:
    threading.current_thread().name = "MAIN"
    t_start = time.perf_counter()
    log_both(
        logging.INFO,
        "MODE=%s | Target=%s | ADMIN=%d MPOS=%d | MAX_THREADS=%d | ACTIVE_USERS=%d | SCALE=%.2f | Log=%s",
        RUN_MODE, BASE_URL, ADMIN_WORKERS, MPOS_WORKERS, MAX_THREADS, ACTIVE_USERS, SEED_SCALE, LOG_FILE,
    )

    seed = ThreadApiClient("SEED-ADMIN", pool_size=min(MAX_THREADS, 64))
    try:
        seed.login(ADMIN_USER, ADMIN_PASS)
        seed.call("seed_session", "GET", ROUTES["auth_session"])
        seed.call("seed_usertypes", "GET", ROUTES["usertypes"])

        loc_n = scaled_count(1000)
        cat_n = scaled_count(1000)
        brd_n = scaled_count(1000)
        sup_n = scaled_count(50)
        t1_n = max(ADMIN_WORKERS, scaled_count(100))
        t2_n = max(MPOS_WORKERS, scaled_count(1000))
        pm_n = scaled_count(1000)
        bat_n = scaled_count(1000)
        prod_n = scaled_count(10000)

        states_cities = [
            ("Uttar Pradesh", "Prayagraj", "UP"), ("Uttar Pradesh", "Lucknow", "UP"),
            ("Maharashtra", "Mumbai", "MH"), ("Delhi", "New Delhi", "DL"),
            ("Rajasthan", "Jaipur", "RJ"), ("Gujarat", "Surat", "GJ"),
        ]

        loc_resps = run_batch_fail_fast("locations", [
            (f"LOC-{i:04d}", (lambda i=i: seed.call("seed_locations", "POST", ROUTES["locations"], json_body={
                "country": "India", "state": states_cities[i % len(states_cities)][0],
                "district": states_cities[i % len(states_cities)][1], "city": states_cities[i % len(states_cities)][1],
                "pincode": f"{110000 + (i % 880000):06d}", "localArea": f"Sector-{i:04d}", "isActive": 1,
            })))
            for i in range(1, loc_n + 1)
        ])
        location_ids = [extract_id(b, "locationId", "location_id", "id") for st, b in loc_resps if isinstance(st, int)]
        location_ids = [x for x in location_ids if x is not None] or [1]

        cat_resps = run_batch_fail_fast("categories", [
            (f"CAT-{i:04d}", (lambda i=i: seed.call("seed_categories", "POST", ROUTES["categories"], json_body={
                "categoryCode": f"CAT-{RUN_TAG}-{i:04d}", "categoryName": f"Cloth Cat {RUN_TAG} #{i:04d}", "isActive": 1,
            })))
            for i in range(1, cat_n + 1)
        ])
        category_ids = [extract_id(b, "categoryId", "category_id", "id") for st, b in cat_resps if isinstance(st, int)]
        category_ids = [x for x in category_ids if x is not None] or [1]

        brd_resps = run_batch_fail_fast("brands", [
            (f"BRD-{i:04d}", (lambda i=i: seed.call("seed_brands", "POST", ROUTES["brands"], json_body={
                "brandCode": f"BRD-{RUN_TAG}-{i:04d}", "brandName": f"Cloth Brand {RUN_TAG} #{i:04d}", "isActive": 1,
            })))
            for i in range(1, brd_n + 1)
        ])
        brand_ids = [extract_id(b, "brandId", "brand_id", "id") for st, b in brd_resps if isinstance(st, int)]
        brand_ids = [x for x in brand_ids if x is not None] or [1]

        sup_resps = run_batch_fail_fast("suppliers", [
            (f"SUP-{i:02d}", (lambda i=i: seed.call("seed_suppliers", "POST", ROUTES["suppliers"], json_body={
                "supplierName": f"Supplier {RUN_TAG} {i:02d}", "supplierCode": f"SUP-{RUN_TAG}-{i:03d}",
                "locationId": location_ids[(i - 1) % len(location_ids)], "isActive": 1,
            })))
            for i in range(1, sup_n + 1)
        ])
        supplier_ids = [extract_id(b, "supplierId", "supplier_id", "id") for st, b in sup_resps if isinstance(st, int)]
        supplier_ids = [x for x in supplier_ids if x is not None] or [1]

        pwd_hash = hashlib.sha256(b"1").hexdigest()
        user_tasks = [
            (f"USR-T1-{i:04d}", (lambda i=i: seed.call("seed_users_t1", "POST", ROUTES["users"], json_body={
                "username": f"t1_{RUN_TAG}_{i:04d}", "emailId": f"t1_{RUN_TAG}_{i:04d}@cmart.local",
                "password": "1", "passwordHash": pwd_hash, "userType": 1,
                "locationId": location_ids[(i - 1) % len(location_ids)], "isActive": 1,
            })))
            for i in range(1, t1_n + 1)
        ] + [
            (f"USR-T2-{i:04d}", (lambda i=i: seed.call("seed_users_t2", "POST", ROUTES["users"], json_body={
                "username": f"t2_{RUN_TAG}_{i:04d}", "emailId": f"t2_{RUN_TAG}_{i:04d}@cmart.local",
                "password": "1", "passwordHash": pwd_hash, "userType": 2,
                "locationId": location_ids[(i - 1) % len(location_ids)], "isActive": 1,
            })))
            for i in range(1, t2_n + 1)
        ]
        run_batch_fail_fast("users", user_tasks)

        pm_resps = run_batch_fail_fast("product_master", [
            (f"PM-{i:04d}", (lambda i=i: seed.call("seed_product_master", "POST", ROUTES["inventory_products"], json_body={
                "productName": f"Master {RUN_TAG} #{i:04d}", "isActive": 1,
            })))
            for i in range(1, pm_n + 1)
        ])
        pm_ids = [extract_id(b, "productId", "product_id", "id") for st, b in pm_resps if isinstance(st, int)]
        pm_ids = [x for x in pm_ids if x is not None] or [1]

        batches = []
        batch_tasks = []
        for i in range(1, bat_n + 1):
            batch_id = f"B-{RUN_TAG}-{i:05d}"
            rec = {
                "batchId": batch_id,
                "productId": pm_ids[(i - 1) % len(pm_ids)],
                "supplierId": supplier_ids[(i - 1) % len(supplier_ids)],
                "categoryId": category_ids[(i - 1) % len(category_ids)],
                "brandId": brand_ids[(i - 1) % len(brand_ids)],
                "productName": f"Item {RUN_TAG} #{i:04d}",
                "purchaseAmount": 500.0,
                "mrp": 750.0,
                "saleAmount": 650.0,
                "batchAmount": 600.0,
            }
            batches.append(rec)
            allowed_batch_body = {
                "productName": rec["productName"],
                "categoryName": "Cloth Cat",
                "categoryCode": "CAT-001",
                "brandName": "Cloth Brand",
                "brandCode": "BRD-001",
                "supplierName": "Supplier 01",
                "invoiceNo": f"INV-{i:05d}",
                "numberOfProduct": 10,
                "purchaseAmount": rec["purchaseAmount"],
                "profitPercentage": 30.0,
                "mrp": rec["mrp"],
                "discountPercentage": 15.0,
                "saleAmount": rec["saleAmount"],
                "discountPercentOnBatch": 20.0,
                "batchAmount": rec["batchAmount"],
            }
            batch_tasks.append((batch_id, (lambda body=allowed_batch_body: seed.call("seed_batches", "POST", ROUTES["inventory_batch"], json_body=body))))
        run_batch_fail_fast("batches", batch_tasks)

        products = []
        prod_tasks = []
        for i in range(1, prod_n + 1):
            b = batches[(i - 1) % len(batches)]
            qr_code = f"QR-{RUN_TAG}-{i:06d}"
            item = {
                "productId": b["productId"],
                "batchId": b["batchId"],
                "productName": b["productName"],
                "qrCode": qr_code,
                "qrImage": TINY_PNG_B64,
                "nop": 1,
                "purchaseAmount": b["purchaseAmount"],
                "mrp": b["mrp"],
                "saleAmount": b["saleAmount"],
                "batchAmount": b["batchAmount"],
                "categoryId": b["categoryId"],
                "brandId": b["brandId"],
            }
            products.append(item)
            prod_tasks.append((qr_code, (lambda body=item: seed.call("seed_products", "POST", ROUTES["products"], json_body=body))))
        run_batch_fail_fast("products", prod_tasks)

        shared = {"batches": batches, "products": products}
        errors: list[str] = []
        err_lock = threading.Lock()

        def guard(fn, name):
            try:
                fn()
            except Exception as exc:
                trigger_stop(f"{name}: {exc}")
                with err_lock:
                    errors.append(f"{name}: {exc}")

        wrapped_threads = [
            threading.Thread(target=guard, args=(lambda i=i: admin_user_thread(i, shared), f"ADMIN-{i:02d}"), name=f"ADMIN-{i:02d}")
            for i in range(1, ADMIN_WORKERS + 1)
        ] + [
            threading.Thread(target=guard, args=(lambda i=i: mpos_user_thread(i, shared), f"MPOS-{i:04d}"), name=f"MPOS-{i:04d}")
            for i in range(1, MPOS_WORKERS + 1)
        ]
        for t in wrapped_threads:
            t.start()
        for t in wrapped_threads:
            t.join()

        if errors or STOP_EVENT.is_set():
            raise LoadTestAbortError(FIRST_FAILURE or "; ".join(errors))

        seed.logout()
        METRICS.dump_summary()
        log_both(logging.INFO, "DONE in %.2fs | Verify MySQL tables: location, categories, brand, supplier, user_name, product_master, product_batch, product, sale, sale_details, scaned_qrcod", time.perf_counter() - t_start)
    except LoadTestAbortError as exc:
        METRICS.dump_summary()
        log_both(logging.ERROR, "ABORTED in %.2fs: %s", time.perf_counter() - t_start, exc)
        raise SystemExit(1)
    finally:
        seed.close()


if __name__ == "__main__":
    main()

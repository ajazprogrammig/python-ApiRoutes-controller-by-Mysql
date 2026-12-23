import hashlib
import io
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
import mysql.connector
import qrcode
from qrcode.constants import ERROR_CORRECT_M

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "6081",
    "database": "cmart",
    "connection_timeout": 60,
    "autocommit": False,
}

BATCH_SIZE = 500
QR_THREADS = min(8, (os.cpu_count() or 4))
QR_BOX_SIZE = 2
RNG = random.Random(20261223)
SCRIPT_START = time.perf_counter()


def log(msg: str) -> None:
    elapsed = time.perf_counter() - SCRIPT_START
    print(f"[{elapsed:7.2f}s] {msg}", flush=True)


def build_json_payload(qr_code: str, product_name: str, batch_id: str, mrp: str, sale_price: str) -> str:
    return json.dumps(
        {
            "qr_code": qr_code,
            "productName": product_name,
            "batchId": batch_id,
            "mrp": mrp,
            "salePrice": sale_price,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def generate_product_qr_png(args: tuple[str, str, str, str, str]) -> bytes:
    qr_code, product_name, batch_id, mrp, sale_price = args
    payload = build_json_payload(qr_code, product_name, batch_id, mrp, sale_price)
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=QR_BOX_SIZE,
        border=4,
    )
    qr.add_data(payload.encode("utf-8"))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def executemany_chunks(conn, cursor, sql: str, rows: list, chunk_size: int = BATCH_SIZE, label: str = "") -> None:
    total = len(rows)
    total_chunks = (total + chunk_size - 1) // chunk_size if total else 0
    for idx, i in enumerate(range(0, total, chunk_size), start=1):
        chunk = rows[i : i + chunk_size]
        cursor.executemany(sql, chunk)
        if label and (idx == 1 or idx == total_chunks or idx % 5 == 0):
            log(f"  -> {label}: chunk {idx}/{total_chunks} ({min(i + chunk_size, total)}/{total})")
    conn.commit()


def seed_locations(conn, cursor) -> list[int]:
    t0 = time.perf_counter()
    log("STEP 1/8: Inserting 1,000 Indian locations...")
    states_cities = [
        ("Uttar Pradesh", "Prayagraj", "UP"), ("Uttar Pradesh", "Lucknow", "UP"),
        ("Uttar Pradesh", "Varanasi", "UP"), ("Uttar Pradesh", "Kanpur Nagar", "UP"),
        ("Maharashtra", "Mumbai", "MH"), ("Maharashtra", "Pune", "MH"),
        ("Gujarat", "Surat", "GJ"), ("Gujarat", "Ahmedabad", "GJ"),
        ("Rajasthan", "Jaipur", "RJ"), ("Rajasthan", "Udaipur", "RJ"),
        ("Tamil Nadu", "Chennai", "TN"), ("Karnataka", "Bengaluru", "KA"),
        ("West Bengal", "Kolkata", "WB"), ("Delhi", "New Delhi", "DL"),
        ("Madhya Pradesh", "Indore", "MP"), ("Bihar", "Patna", "BR"),
    ]
    areas = ["Market Road", "Civil Lines", "Station Bazaar", "Gandhi Chowk", "Main Chowk", "Textile Hub"]

    rows = [
        (
            "India",
            states_cities[i % len(states_cities)][0],
            states_cities[i % len(states_cities)][1],
            states_cities[i % len(states_cities)][1],
            f"{110000 + (i % 880000):06d}",
            f"{areas[i % len(areas)]} Sector-{i:04d}",
            f"{states_cities[i % len(states_cities)][2]}-D{(i % 90) + 10}",
            states_cities[i % len(states_cities)][2],
            1, 0, 1,
        )
        for i in range(1, 1001)
    ]
    sql = """
        INSERT INTO location (
            country, state, district, city, pincode, local_area,
            district_code, state_code, is_active, is_deleted, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    executemany_chunks(conn, cursor, sql, rows, label="location")
    cursor.execute("SELECT location_id FROM location ORDER BY location_id ASC")
    ids = [r[0] for r in cursor.fetchall()]
    log(f"DONE STEP 1/8: {len(ids)} locations ({time.perf_counter() - t0:.2f}s)")
    return ids


def seed_categories(conn, cursor) -> list[int]:
    t0 = time.perf_counter()
    log("STEP 2/8: Inserting 1,000 cloth categories...")
    bases = [
        "Sarees", "Kurtis", "Salwar Suits", "Lehengas", "Dupattas", "School Uniforms",
        "Shirts", "T-Shirts", "Trousers", "Jeans", "Blazers", "Sherwanis", "Kids Wear",
        "Ethnic Sets", "Nightwear", "Winter Jackets", "Shawls", "Suiting Shirting",
        "Fabrics", "Innerwear", "Tracksuits", "Gowns", "Palazzo Sets", "Stoles",
    ]
    styles = ["Cotton", "Silk", "Linen", "Festive", "Daily", "Bridal", "Printed", "Handloom", "Formal", "Casual"]
    rows = [
        (f"CAT-{i:04d}", f"{bases[i % len(bases)]} - {styles[(i // len(bases)) % len(styles)]} #{i:04d}", 1, 0, 1)
        for i in range(1, 1001)
    ]
    executemany_chunks(
        conn, cursor,
        "INSERT INTO categories (category_code, category_name, is_active, is_deleted, created_by) VALUES (%s, %s, %s, %s, %s)",
        rows, label="categories",
    )
    cursor.execute("SELECT category_id FROM categories ORDER BY category_id ASC")
    ids = [r[0] for r in cursor.fetchall()]
    log(f"DONE STEP 2/8: {len(ids)} categories ({time.perf_counter() - t0:.2f}s)")
    return ids


def seed_brands(conn, cursor) -> list[int]:
    t0 = time.perf_counter()
    log("STEP 3/8: Inserting 1,000 cloth brands...")
    prefixes = [
        "Laxmipati", "Raymond", "Arvind", "Manyavar", "FabIndia", "Biba", "W",
        "Allen", "Peter", "Van", "Siyaram", "Donear", "Reid", "Monte", "Rupa", "Jockey",
    ]
    suffixes = ["Attire", "Weaves", "Threads", "Studio", "Label", "Textiles", "Co", "Craft"]
    rows = [
        (f"BRD-{i:04d}", f"{prefixes[i % len(prefixes)]} {suffixes[(i // len(prefixes)) % len(suffixes)]} {i:04d}", 1, 0, 1)
        for i in range(1, 1001)
    ]
    executemany_chunks(
        conn, cursor,
        "INSERT INTO brand (brand_code, brand_name, is_active, is_deleted, created_by) VALUES (%s, %s, %s, %s, %s)",
        rows, label="brand",
    )
    cursor.execute("SELECT brand_id FROM brand ORDER BY brand_id ASC")
    ids = [r[0] for r in cursor.fetchall()]
    log(f"DONE STEP 3/8: {len(ids)} brands ({time.perf_counter() - t0:.2f}s)")
    return ids


def seed_suppliers(conn, cursor, location_ids: list[int]) -> list[tuple[int, str]]:
    t0 = time.perf_counter()
    log("STEP 4/8: Inserting 50 suppliers...")
    rows = [
        (
            f"Cloth Supplier House {i:02d}", f"SUP-{i:03d}", f"Contact Person {i:02d}",
            f"9{800000000 + i:09d}", f"supplier{i:02d}@cmart-dummy.local",
            location_ids[(i - 1) % len(location_ids)], 1, 0, 1,
        )
        for i in range(1, 51)
    ]
    executemany_chunks(
        conn, cursor,
        """
        INSERT INTO supplier (
            supplier_name, supplier_code, contact_person, mobile, email,
            location_id, is_active, is_deleted, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows, label="supplier",
    )
    cursor.execute("SELECT supplier_id, supplier_name FROM supplier ORDER BY supplier_id ASC")
    suppliers = cursor.fetchall()
    log(f"DONE STEP 4/8: {len(suppliers)} suppliers ({time.perf_counter() - t0:.2f}s)")
    return suppliers


def seed_users(conn, cursor, location_ids: list[int]) -> tuple[list[int], list[int]]:
    t0 = time.perf_counter()
    log("STEP 5/8: Inserting 100 type-1 and 1,000 type-2 users...")
    pwd_hash = hashlib.sha256(b"1").hexdigest()
    rows = []
    seq = 1
    for i in range(1, 101):
        rows.append((f"admin_t1_{i:04d}", f"t1_user_{i:04d}@cmart-dummy.local", pwd_hash, 1, location_ids[(seq - 1) % len(location_ids)], 1, 0, 1))
        seq += 1
    for i in range(1, 1001):
        rows.append((f"mpos_t2_{i:04d}", f"t2_user_{i:04d}@cmart-dummy.local", pwd_hash, 2, location_ids[(seq - 1) % len(location_ids)], 1, 0, 1))
        seq += 1
    executemany_chunks(
        conn, cursor,
        """
        INSERT INTO user_name (
            username, email_id, password_hash, user_type, location_id,
            is_active, is_deleted, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows, label="user_name",
    )
    cursor.execute("SELECT userid FROM user_name WHERE user_type = 2 ORDER BY userid ASC")
    mpos_ids = [r[0] for r in cursor.fetchall()]
    cursor.execute("SELECT userid FROM user_name ORDER BY userid ASC")
    all_user_ids = [r[0] for r in cursor.fetchall()]
    log(f"DONE STEP 5/8: {len(all_user_ids)} users ({time.perf_counter() - t0:.2f}s)")
    return mpos_ids, all_user_ids


def seed_product_master(conn, cursor) -> list[tuple[int, str]]:
    t0 = time.perf_counter()
    log("STEP 6/8: Inserting 1,000 product_master rows...")
    items = [
        "Laxmipati Georgette Saree", "Cotton Kurta Set", "Boys School Shirt",
        "Girls Uniform Skirt", "Linen Formal Shirt", "Chinos Trouser",
        "Banarasi Silk Dupatta", "Kids Party Frock", "Woolen Shawl", "Denim Jeans",
    ]
    rows = [(f"{items[i % len(items)]} #{i:04d}", 1, 0, 1) for i in range(1, 1001)]
    executemany_chunks(
        conn, cursor,
        "INSERT INTO product_master (product_name, is_active, is_deleted, created_by) VALUES (%s, %s, %s, %s)",
        rows, label="product_master",
    )
    cursor.execute("SELECT product_id, product_name FROM product_master ORDER BY product_id ASC")
    masters = cursor.fetchall()
    log(f"DONE STEP 6/8: {len(masters)} masters ({time.perf_counter() - t0:.2f}s)")
    return masters


def seed_product_batches(conn, cursor, masters, suppliers) -> list[dict]:
    t0 = time.perf_counter()
    log("STEP 7/8a: Inserting 1,000 product_batch rows...")
    batches, rows = [], []
    for i in range(1, 1001):
        batch_id = f"BATCH-{i:05d}"
        product_id, product_name = masters[(i - 1) % len(masters)]
        supplier_id, supplier_name = suppliers[(i - 1) % len(suppliers)]
        purchase_price = round(RNG.uniform(250.0, 1400.0), 2)
        profit_pct = round(RNG.uniform(12.0, 45.0), 2)
        mrp = round(purchase_price * (1.0 + profit_pct / 100.0), 2)
        disc_mrp = round(RNG.uniform(5.0, 25.0), 2)
        disc_batch = round(RNG.uniform(10.0, 35.0), 2)
        sale_amount = round(mrp * (1.0 - disc_mrp / 100.0), 2)
        batch_amount = round(mrp * (1.0 - disc_batch / 100.0), 2)
        rows.append((
            batch_id, product_id, supplier_id, supplier_name, f"SB-{i:04d}",
            f"2026-{(i % 11) + 1:02d}-{(i % 27) + 1:02d}",
            f"2025-{(i % 11) + 1:02d}-10", f"2028-{(i % 11) + 1:02d}-10",
            purchase_price, mrp, batch_amount, 10.0, 10.0, 0.0,
            f"INV-{20260000 + i}", "ACTIVE", "Seeded batch", 1, 0, 1,
        ))
        batches.append({
            "batch_id": batch_id, "product_id": product_id, "product_name": product_name,
            "purchase_price": purchase_price, "profit_pct": profit_pct, "mrp": mrp,
            "disc_mrp": disc_mrp, "sale_amount": sale_amount, "disc_batch": disc_batch,
            "batch_amount": batch_amount,
        })
    executemany_chunks(
        conn, cursor,
        """
        INSERT INTO product_batch (
            batch_id, product_id, supplier_id, supplier_name, supplier_batch_no,
            purchase_date, manufacturing_date, expiry_date, purchase_price, mrp,
            selling_price, quantity_received, quantity_available, quantity_damaged,
            invoice_no, batch_status, remarks, is_active, is_deleted, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows, label="product_batch",
    )
    log(f"DONE STEP 7/8a: {len(batches)} batches ({time.perf_counter() - t0:.2f}s)")
    return batches


def seed_products_10k(conn, cursor, batches, category_ids, brand_ids) -> list[dict]:
    t0 = time.perf_counter()
    log(f"STEP 7/8b: Multithreading QR PNGs (threads={QR_THREADS}) & inserting 10,000 products...")
    insert_sql = """
        INSERT INTO product (
            product_id, batch_id, product_name, qr_code, qr_image,
            nop, purchase_amount, profit_percent, mrp, discount_percent,
            sale_amount, discount_percent_on_batch, batch_amount,
            category_id, brand_id, description, is_active, is_deleted, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    seeded_products = []
    meta = []
    qr_jobs = []
    for i in range(1, 10001):
        b = batches[(i - 1) % len(batches)]
        qr_code = f"QR-CMART-{i:06d}"
        cat_id = category_ids[(i - 1) % len(category_ids)]
        brd_id = brand_ids[(i - 1) % len(brand_ids)]
        meta.append((b, qr_code, cat_id, brd_id))
        qr_jobs.append((qr_code, b["product_name"], b["batch_id"], f"{b['mrp']:.2f}", f"{b['sale_amount']:.2f}"))
        seeded_products.append({
            "product_id": b["product_id"], "batch_id": b["batch_id"],
            "product_name": b["product_name"], "qr_code": qr_code,
            "mrp": b["mrp"], "purchase_price": b["purchase_price"],
            "sale_amount": b["sale_amount"], "batch_amount": b["batch_amount"],
        })

    with ThreadPoolExecutor(max_workers=QR_THREADS) as pool:
        png_blobs = list(pool.map(generate_product_qr_png, qr_jobs, chunksize=50))
    log(f"  -> Generated 10,000 QR PNGs in {time.perf_counter() - t0:.2f}s. Inserting into MySQL...")

    rows = [
        (
            b["product_id"], b["batch_id"], b["product_name"], qr_code, qr_blob,
            1, b["purchase_price"], b["profit_pct"], b["mrp"], b["disc_mrp"],
            b["sale_amount"], b["disc_batch"], b["batch_amount"],
            cat_id, brd_id, "Seeded QR product", 1, 0, 1,
        )
        for (b, qr_code, cat_id, brd_id), qr_blob in zip(meta, png_blobs)
    ]
    executemany_chunks(conn, cursor, insert_sql, rows, chunk_size=BATCH_SIZE, label="product")
    log(f"DONE STEP 7/8b: {len(seeded_products)} products ({time.perf_counter() - t0:.2f}s)")
    return seeded_products


def seed_sales_and_scans(conn, cursor, products, mpos_ids, all_user_ids) -> None:
    t0 = time.perf_counter()
    log("STEP 8/8: Inserting scaned_qrcod, sale, sale_details, bill_counter...")
    now_ms = int(time.time() * 1000)
    scan_rows = [
        (
            products[(i * 3) % len(products)]["qr_code"],
            now_ms - (4001 - i) * 60_000,
            1 if i <= 3000 else 0,
            mpos_ids[(i - 1) % len(mpos_ids)] if i % 10 != 0 else all_user_ids[(i - 1) % len(all_user_ids)],
            mpos_ids[(i - 1) % len(mpos_ids)] if i % 10 != 0 else all_user_ids[(i - 1) % len(all_user_ids)],
        )
        for i in range(1, 4001)
    ]
    executemany_chunks(
        conn, cursor,
        "INSERT INTO scaned_qrcod (q_rcode, date_time, status, userid, created_by) VALUES (%s, %s, %s, %s, %s)",
        scan_rows, label="scaned_qrcod",
    )

    sale_rows, detail_rows = [], []
    last_bill = 10000
    for b_idx in range(1, 501):
        bill_no = last_bill + b_idx
        actor_id = mpos_ids[(b_idx - 1) % len(mpos_ids)]
        bill_total = 0.0
        for l_idx in range(4):
            p = products[(b_idx * 7 + l_idx * 13) % len(products)]
            mode = "BATCH" if (b_idx + l_idx) % 2 == 0 else "ITEM"
            qty = RNG.randint(1, 3)
            sale_price = p["batch_amount"] if mode == "BATCH" else p["sale_amount"]
            purchase_price = p["purchase_price"]
            line_total = round(sale_price * qty, 2)
            profit_loss = round((sale_price - purchase_price) * qty, 2)
            bill_total = round(bill_total + line_total, 2)
            detail_rows.append((
                bill_no, p["product_id"], p["batch_id"], p["qr_code"], mode,
                p["product_name"], p["mrp"], sale_price, purchase_price,
                qty, line_total, profit_loss, actor_id,
            ))
        sale_rows.append((bill_no, bill_total, actor_id))

    executemany_chunks(conn, cursor, "INSERT INTO sale (bill_number, total_amount, created_by) VALUES (%s, %s, %s)", sale_rows, label="sale")
    executemany_chunks(
        conn, cursor,
        """
        INSERT INTO sale_details (
            bill_number, product_id, batch_id, qr_code, sale_mode,
            product_name, mrp, sale_price, purchase_price,
            quantity, line_total, profit_loss, created_by
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        detail_rows, label="sale_details",
    )

    final_bill = last_bill + 500
    cursor.execute(
        "INSERT INTO bill_counter (id, last_bill_number, created_by) VALUES (1, %s, 1) ON DUPLICATE KEY UPDATE last_bill_number = VALUES(last_bill_number)",
        (final_bill,),
    )
    conn.commit()
    log(f"DONE STEP 8/8: bill_counter={final_bill} ({time.perf_counter() - t0:.2f}s)")


def main() -> None:
    log(f"Connecting to MySQL {DB_CONFIG['host']}:{DB_CONFIG['port']} db={DB_CONFIG['database']}...")
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor()
        location_ids = seed_locations(conn, cur)
        category_ids = seed_categories(conn, cur)
        brand_ids = seed_brands(conn, cur)
        suppliers = seed_suppliers(conn, cur, location_ids)
        mpos_ids, all_user_ids = seed_users(conn, cur, location_ids)
        masters = seed_product_master(conn, cur)
        batches = seed_product_batches(conn, cur, masters, suppliers)
        products = seed_products_10k(conn, cur, batches, category_ids, brand_ids)
        seed_sales_and_scans(conn, cur, products, mpos_ids, all_user_ids)

        for tbl in ["location", "categories", "brand", "supplier", "user_name", "product_master", "product_batch", "product", "scaned_qrcod", "sale", "sale_details", "bill_counter"]:
            cur.execute(f"SELECT COUNT(*) FROM `{tbl}`")
            log(f"  - {tbl:<16}: {cur.fetchone()[0]}")
        log(f"ALL DONE in {time.perf_counter() - SCRIPT_START:.2f}s.")
    except Exception as exc:
        log(f"FAILED: {exc}")
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()

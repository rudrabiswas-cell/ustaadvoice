import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = os.getenv(
    "DB_PATH",
    str(Path(__file__).resolve().parent.parent / "data" / "ustaadvoice.db"),
)


def get_conn() -> sqlite3.Connection:
    Path(DEFAULT_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(force_reset: bool = False) -> None:
    if force_reset and os.path.exists(DEFAULT_DB_PATH):
        os.remove(DEFAULT_DB_PATH)

    conn = get_conn()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS sellable_inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL,
            stock_qty INTEGER NOT NULL DEFAULT 0,
            unit_cost REAL NOT NULL DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS working_shop_tools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tool_name TEXT NOT NULL,
            expense_cost REAL NOT NULL,
            purchased_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            bike_number TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS job_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            bike_number TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            labor_charge REAL NOT NULL DEFAULT 0.0,
            total_bill REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS job_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_card_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            qty INTEGER NOT NULL DEFAULT 1,
            unit_cost REAL NOT NULL,
            selling_price REAL NOT NULL,
            piece_margin REAL NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vendor_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vendor_name TEXT NOT NULL,
            item_name TEXT NOT NULL,
            qty INTEGER NOT NULL,
            unit_cost REAL NOT NULL,
            total_paid REAL NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS accent_profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            spoken_phrase TEXT UNIQUE NOT NULL,
            mapped_canonical TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT 'inventory'
        );

        CREATE TABLE IF NOT EXISTS voice_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )

    cur.execute("SELECT COUNT(*) AS cnt FROM sellable_inventory")
    if cur.fetchone()["cnt"] == 0:
        seed_demo_data(conn)

    conn.commit()
    conn.close()


def seed_demo_data(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    now = datetime.now()
    five_days_ago = (now - timedelta(days=5)).isoformat(timespec="seconds")
    ten_days_ago = (now - timedelta(days=10)).isoformat(timespec="seconds")

    # 1. Sellable Inventory (Cost of Goods Sold)
    inventory_rows = [
        ("Motul Engine Oil", "Engine Oils", 10, 300.0),
        ("Castrol Oil", "Engine Oils", 8, 280.0),
        ("Small MRF Tire", "Small Tire", 5, 1000.0),
        ("Big Rear Tire", "Big Tire", 4, 2200.0),
        ("Tractor Tire", "Tractor Tire", 2, 8000.0),
        ("Clutch Wire", "Spare Parts", 15, 100.0),
        ("Brake Shoe", "Spare Parts", 12, 180.0),
    ]
    cur.executemany(
        "INSERT INTO sellable_inventory (name, category, stock_qty, unit_cost) VALUES (?, ?, ?, ?)",
        inventory_rows,
    )

    # 2. Working Shop Tools (Non-Sellable Capital Expenses)
    cur.execute(
        "INSERT INTO working_shop_tools (tool_name, expense_cost, purchased_at) VALUES (?, ?, ?)",
        ("Hydraulic Air Jack", 2400.0, ten_days_ago),
    )

    # 3. Customers (Includes two 'Ramesh' profiles for duplicate-name clarification demo)
    customers = [
        ("Ramesh", "Pulsar 4412", "+91-9876543210"),
        ("Ramesh", "Splendor 8810", "+91-9811122334"),
        ("Vikram", "Activa 1904", "+91-9900112233"),
        ("Suresh", "Bullet 7701", "+91-9822334455"),
    ]
    cur.executemany(
        "INSERT INTO customers (name, bike_number, phone) VALUES (?, ?, ?)",
        customers,
    )

    # 4. Prior 30-Day Completed Jobs (powers Monthly Profit & Ramesh Lifetime Profit)
    cur.execute(
        """
        INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at)
        VALUES (1, 'Ramesh', 'Pulsar 4412', 'closed', 400.0, 3600.0, ?)
        """,
        (five_days_ago,),
    )
    ramesh_old_job = cur.lastrowid
    cur.execute(
        """
        INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at)
        VALUES (?, 'Big Rear Tire', 'Big Tire', 1, 2200.0, 2800.0, 600.0, ?)
        """,
        (ramesh_old_job, five_days_ago),
    )
    cur.execute(
        """
        INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at)
        VALUES (?, 'Motul Engine Oil', 'Engine Oils', 1, 300.0, 400.0, 100.0, ?)
        """,
        (ramesh_old_job, five_days_ago),
    )

    cur.execute(
        """
        INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at)
        VALUES (4, 'Suresh', 'Bullet 7701', 'closed', 1200.0, 11400.0, ?)
        """,
        (ten_days_ago,),
    )
    suresh_old_job = cur.lastrowid
    cur.execute(
        """
        INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at)
        VALUES (?, 'Tractor Tire', 'Tractor Tire', 1, 8000.0, 10200.0, 2200.0, ?)
        """,
        (suresh_old_job, ten_days_ago),
    )

    # 5. B2B Vendor Purchase Log
    cur.execute(
        """
        INSERT INTO vendor_logs (vendor_name, item_name, qty, unit_cost, total_paid, created_at)
        VALUES ('Gupta Spares', 'Motul Engine Oil', 10, 300.0, 3000.0, ?)
        """,
        (ten_days_ago,),
    )

    # 6. Saved Voice & Accent Dictionary
    accents = [
        ("motal mobil", "Motul Engine Oil", "inventory"),
        ("motul oil", "Motul Engine Oil", "inventory"),
        ("mobil", "Motul Engine Oil", "inventory"),
        ("castrol mobil", "Castrol Oil", "inventory"),
        ("chota tayar", "Small MRF Tire", "inventory"),
        ("chota mrf", "Small MRF Tire", "inventory"),
        ("small mrf tayar", "Small MRF Tire", "inventory"),
        ("bada tayar", "Big Rear Tire", "inventory"),
        ("traktar tayar", "Tractor Tire", "inventory"),
        ("tractor tyre", "Tractor Tire", "inventory"),
        ("klach taar", "Clutch Wire", "inventory"),
        ("pana", "Wrench Set", "tool"),
        ("paana", "Wrench Set", "tool"),
        ("wrench", "Wrench Set", "tool"),
        ("wrench set", "Wrench Set", "tool"),
        ("jack", "Hydraulic Jack", "tool"),
    ]
    cur.executemany(
        "INSERT INTO accent_profile (spoken_phrase, mapped_canonical, target_type) VALUES (?, ?, ?)",
        accents,
    )

    # 7. Owner Voiceprint Settings
    cur.executemany(
        "INSERT INTO voice_settings (key, value) VALUES (?, ?)",
        [
            ("owner_name", "Raju Ustaad"),
            ("voiceprint_locked", "true"),
            ("preferred_language", "hi-IN / en-IN (Hinglish)"),
        ],
    )


def get_full_state(person_filter: Optional[str] = None) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()

    inventory = [dict(r) for r in cur.execute("SELECT * FROM sellable_inventory ORDER BY category, name")]
    tools = [dict(r) for r in cur.execute("SELECT * FROM working_shop_tools ORDER BY id DESC")]
    customers = [dict(r) for r in cur.execute("SELECT * FROM customers ORDER BY name, bike_number")]
    vendor_logs = [dict(r) for r in cur.execute("SELECT * FROM vendor_logs ORDER BY id DESC")]
    accents = [dict(r) for r in cur.execute("SELECT * FROM accent_profile ORDER BY id DESC")]
    settings = {r["key"]: r["value"] for r in cur.execute("SELECT key, value FROM voice_settings")}

    # Separate clean queries instead of complex SQL JOINs
    raw_cards = [dict(r) for r in cur.execute("SELECT * FROM job_cards ORDER BY id DESC")]
    all_items = [dict(r) for r in cur.execute("SELECT * FROM job_items ORDER BY id ASC")]

    items_by_card: Dict[int, List[Dict[str, Any]]] = {}
    for item in all_items:
        items_by_card.setdefault(item["job_card_id"], []).append(item)

    for card in raw_cards:
        card["items"] = items_by_card.get(card["id"], [])
        card["part_margin_total"] = round(sum(i["piece_margin"] for i in card["items"]), 2)

    analytics = compute_analytics(raw_cards, all_items, tools, vendor_logs, person_filter)
    conn.close()

    return {
        "engine_mode": "Gemini Hybrid" if os.getenv("GEMINI_API_KEY") else "Local Hinglish Engine (Zero-Key Mode)",
        "gemini_key_set": bool(os.getenv("GEMINI_API_KEY")),
        "sellable_inventory": inventory,
        "working_shop_tools": tools,
        "customers": customers,
        "job_cards": raw_cards,
        "vendor_logs": vendor_logs,
        "accent_profile": accents,
        "voice_settings": settings,
        "analytics": analytics,
    }


def compute_analytics(
    cards: List[Dict[str, Any]],
    items: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    vendor_logs: List[Dict[str, Any]],
    person_filter: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now()
    today_prefix = now.strftime("%Y-%m-%d")
    thirty_days_ago = (now - timedelta(days=30)).isoformat(timespec="seconds")

    def calc_window(only_today: bool) -> Dict[str, float]:
        if only_today:
            w_cards = [c for c in cards if c["created_at"].startswith(today_prefix)]
            w_tools = [t for t in tools if t["purchased_at"].startswith(today_prefix)]
        else:
            w_cards = [c for c in cards if c["created_at"] >= thirty_days_ago]
            w_tools = [t for t in tools if t["purchased_at"] >= thirty_days_ago]

        w_card_ids = {c["id"] for c in w_cards}
        w_items = [i for i in items if i["job_card_id"] in w_card_ids]

        gross_sales = sum(i["selling_price"] * i["qty"] for i in w_items) + sum(c["labor_charge"] for c in w_cards)
        cogs = sum(i["unit_cost"] * i["qty"] for i in w_items)
        part_profit = sum(i["piece_margin"] for i in w_items if i["piece_margin"] > 0)
        part_loss = sum(abs(i["piece_margin"]) for i in w_items if i["piece_margin"] < 0)
        labor_total = sum(c["labor_charge"] for c in w_cards)
        tool_expenses = sum(t["expense_cost"] for t in w_tools)
        net_profit = (part_profit - part_loss) + labor_total - tool_expenses

        return {
            "gross_sales": round(gross_sales, 2),
            "cost_of_goods": round(cogs, 2),
            "piece_profit": round(part_profit, 2),
            "piece_loss": round(part_loss, 2),
            "labor_earned": round(labor_total, 2),
            "tool_expenses": round(tool_expenses, 2),
            "net_profit": round(net_profit, 2),
        }

    # Single-person profit & vendor ledger
    people_summary: Dict[str, Dict[str, Any]] = {}
    for card in cards:
        cname = card["customer_name"]
        entry = people_summary.setdefault(
            cname,
            {"name": cname, "role": "Customer", "visits": 0, "total_billed": 0.0, "net_profit": 0.0},
        )
        entry["visits"] += 1
        entry["total_billed"] = round(entry["total_billed"] + card["total_bill"], 2)
        entry["net_profit"] = round(entry["net_profit"] + card["part_margin_total"] + card["labor_charge"], 2)

    for v in vendor_logs:
        vname = v["vendor_name"]
        entry = people_summary.setdefault(
            vname,
            {"name": vname, "role": "B2B Vendor", "orders": 0, "total_purchased": 0.0},
        )
        entry["orders"] += 1
        entry["total_purchased"] = round(entry["total_purchased"] + v["total_paid"], 2)

    piece_audit = [
        {
            "job_card_id": i["job_card_id"],
            "item_name": i["item_name"],
            "qty": i["qty"],
            "unit_cost": i["unit_cost"],
            "selling_price": i["selling_price"],
            "piece_margin": i["piece_margin"],
            "is_loss": i["piece_margin"] < 0,
            "created_at": i["created_at"],
        }
        for i in reversed(items)
    ]

    selected_person = None
    if person_filter:
        for k, v in people_summary.items():
            if person_filter.lower() in k.lower():
                selected_person = v
                break

    return {
        "day": calc_window(only_today=True),
        "month": calc_window(only_today=False),
        "people": list(people_summary.values()),
        "selected_person": selected_person,
        "piece_audit": piece_audit,
}

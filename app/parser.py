import difflib
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.database import get_conn, get_full_state, init_db

HINDI_NUMBERS = {
    "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4",
    "paanch": "5", "panch": "5", "chhe": "6", "saat": "7", "aath": "8",
    "nau": "9", "das": "10", "bees": "20", "pachaas": "50",
}

DEVANAGARI_MAP = {
    "बंद कर दो": "band karo",
    "बन कर दो": "band karo",
    "बंद करो": "band karo",
    "बंद": "band",
    "खाता": "bill",
    "खाते": "bill",
    "शिफ्ट": "shift",
    "सिफ्ट": "shift",
    "शिव": "shift",
    "कुछ नया": "kuch naya",
    "नया": "naya",
    "सीखिए": "sikhiye",
    "सीखो": "sikho",
    "सिखाओ": "sikhao",
    "रिकॉर्ड": "record",
    "हाँ": "haan",
    "हां": "haan",
    "नहीं": "nahi",
    "छोड़ो": "chhodo",
    "आज का": "aaj ka",
    "आज": "aaj",
    "महीने का": "mahine",
    "महीने": "mahine",
    "हिसाब": "hisaab",
    "दिखाओ": "dikhao",
    "बताओ": "batao",
    "प्रॉफिट": "profit",
    "मुनाफा": "profit",
    "लॉस": "loss",
    "नुकसान": "loss",
    "रमेश": "ramesh",
    "सुरेश": "suresh",
    "विक्रम": "vikram",
    "गुप्ता": "gupta",
    "पलसार": "pulsar",
    "पल्सर": "pulsar",
    "स्प्लेंडर": "splendor",
    "एक्टिवा": "activa",
    "बुलेट": "bullet",
    "टायर": "tire",
    "मोबिल": "mobil",
    "ऑयल": "oil",
    "तेल": "oil",
    "पाना": "pana",
    "रिंच": "wrench",
    "लेबर": "labor",
    "मजदूरी": "labor",
    "खोलो": "kholo",
    "लगाओ": "lagao",
    "डालो": "daalo",
    "लिखो": "likho",
    "जोड़ो": "jodo",
    "आया": "aaya",
    "लिया": "liya",
    "खरीदा": "kharida",
    "रुपये": "rupees",
    "रुपए": "rupees",
    "और": "aur",
    "से": "se",
    "में": "mein",
    "का": "ka",
    "के": "ke",
    "की": "ki",
    "एक": "1",
    "दो": "2",
    "तीन": "3",
    "चार": "4",
    "पांच": "5",
    "दस": "10",
}

TOOL_KEYWORDS = [
    "wrench set", "wrench", "pana", "paana", "spanner", "jack",
    "hammer", "hathoda", "compressor", "screwdriver", "pechkas", "plier", "tool",
]

NAME_STOPWORDS = {
    "aaj", "mahine", "dukaan", "mera", "tera", "uska", "ek", "do", "naya", "new",
    "bill", "khata", "account", "shift", "shiv", "small", "big", "tractor", "motul",
    "castrol", "tire", "tyre", "oil", "mobil", "wrench", "pana", "clutch", "brake",
    "pulsar", "splendor", "activa", "bullet", "apache", "shine", "honda", "bike",
    "kholo", "open", "start", "band", "karo", "profit", "loss", "hisaab", "for", "ka", "ke", "ki",
}

WAKE_WORD_RE = re.compile(
    r"^(?:hey|oye|hello|hi|ok|okay|suno|sun|हे|ओए)?\s*(?:ustaad|ustad|ustadh|उस्ताद)\b[\s,!.:-]*",
    re.I,
)
TEACH_START_RE = re.compile(
    r"\b(?:kuch naya|naya command|naya shabd|naya word|sikhiye|sikho|seekho|sikhao|teach me|learn new|record new)\b",
    re.I,
)
YES_RE = re.compile(r"\b(?:haan|han|yes|yeah|yup|ok|okay|kar lo|karlo|record|ji|sahi|theek)\b", re.I)
NO_RE = re.compile(r"\b(?:na|naa|no|nahi|nahin|cancel|chhodo|mat|rehne do|stop)\b", re.I)
STOP_SHIFT_RE = re.compile(
    r"\b(?:(?:shift|shiv|shif|mic)\s+(?:band|ban|close|stop|pause)|(?:stop|pause)\s+(?:shift|listening))\b",
    re.I,
)
VENDOR_RE = re.compile(
    r"\b(?:se|from|aaya|received|restock|kharida|bought|liya|spares|distributors)\b",
    re.I,
)
ANALYTICS_RE = re.compile(
    r"\b(?:hisaab|hisab|profit|loss|summary|dikhao|batao|mahine|aaj ka|kitna)\b",
    re.I,
)
CLOSE_RE = re.compile(
    r"\b(?:band kar do|band karo|ban kar do|bill band|khata band|close|finalize|finish|bill banao|receipt|checkout)\b",
    re.I,
)
BILLING_VERBS_RE = re.compile(
    r"\b(?:bill|khata|kholo|lagao|add|becho|charge|daalo|jodo|likho)\b",
    re.I,
)


def strip_wake_word(text: str) -> Tuple[str, bool]:
    cleaned = text.strip()
    if WAKE_WORD_RE.match(cleaned):
        return WAKE_WORD_RE.sub("", cleaned, count=1).strip(), True
    return cleaned, False


def _apply_accent_map(text: str, accent_map: Dict[str, Tuple[str, str]]) -> str:
    if not accent_map:
        return text
    pattern = re.compile(
        "|".join(re.escape(p) for p in sorted(accent_map.keys(), key=len, reverse=True))
    )
    return pattern.sub(lambda m: accent_map[m.group(0)][0].lower(), text)


def normalize_hinglish(text: str, accent_map: Dict[str, Tuple[str, str]]) -> str:
    cleaned = text.lower().strip()
    cleaned = _apply_accent_map(cleaned, accent_map)

    for hi in sorted(DEVANAGARI_MAP.keys(), key=len, reverse=True):
        if hi in cleaned:
            cleaned = cleaned.replace(hi, f" {DEVANAGARI_MAP[hi]} ")

    cleaned = re.sub(r"\b(?:band|ban)\s+kar\s+do\b", "band karo", cleaned)
    cleaned = re.sub(r"(\d),(\d)", r"\1\2", cleaned)
    cleaned = re.sub(r"₹|\brs\.?\b|\brupaye\b|\brupees\b|\brupee\b", " ", cleaned)

    tokens = [HINDI_NUMBERS.get(tok, tok) for tok in cleaned.split()]
    cleaned = " ".join(tokens)
    cleaned = _apply_accent_map(cleaned, accent_map)
    return re.sub(r"\s+", " ", cleaned).strip()


def load_accent_map(conn) -> Dict[str, Tuple[str, str]]:
    rows = conn.execute(
        "SELECT spoken_phrase, mapped_canonical, target_type FROM accent_profile"
    ).fetchall()
    return {
        r["spoken_phrase"].lower(): (r["mapped_canonical"], r["target_type"])
        for r in rows
    }


def match_inventory_item(
    text: str, inventory_rows: List[Dict[str, Any]]
) -> Tuple[Optional[Dict[str, Any]], float]:
    lower = text.lower()
    for row in inventory_rows:
        if row["name"].lower() in lower:
            return row, 1.0

    best_item, best_score = None, 0.0
    words = [w for w in lower.split() if len(w) >= 3]
    candidates = [
        " ".join(words[i : i + n])
        for n in (1, 2, 3)
        for i in range(len(words) - n + 1)
    ]
    for row in inventory_rows:
        rname = row["name"].lower()
        for cand in candidates:
            score = difflib.SequenceMatcher(None, cand, rname).ratio()
            if score > best_score:
                best_score = score
                best_item = row
    return (best_item, best_score) if best_score >= 0.76 else (None, best_score)


def detect_tool_name(text: str) -> Optional[str]:
    lower = text.lower()
    for kw in TOOL_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            if "wrench" in kw or "pana" in kw or "paana" in kw:
                return "Wrench Set"
            if "jack" in kw:
                return "Hydraulic Jack"
            return kw.title()
    return None


def extract_numbers(text: str) -> List[float]:
    return [float(n) for n in re.findall(r"\b\d+(?:\.\d+)?\b", text)]


def extract_bike_number(text: str) -> Optional[str]:
    match = re.search(
        r"(pulsar|splendor|activa|bullet|apache|shine|honda|bike)\s*(\d{3,4})",
        text,
        re.I,
    )
    if match:
        return f"{match.group(1).title()} {match.group(2)}"
    digits = re.search(r"\b(\d{4})\b", text)
    if digits:
        return f"Bike {digits.group(1)}"
    return None


def extract_new_customer_name(text: str) -> Optional[str]:
    patterns = [
        r"\b([a-z]{3,16})\s+(?:ka|ke|ki)\s+(?:naya\s+|new\s+)?(?:bill|khata|account|pulsar|splendor|activa|bullet|apache|shine|honda|bike)\b",
        r"\b(?:naya|new)\s+(?:bill|khata|customer)\s+(?:kholo\s+|open\s+)?(?:for\s+)?([a-z]{3,16})\b",
        r"\b(?:open|start)\s+(?:a\s+)?(?:new\s+)?(?:bill|khata)\s+(?:for\s+)?([a-z]{3,16})\b",
        r"\b(?:bill|khata)\s+kholo\s+([a-z]{3,16})\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            cand = m.group(1).lower()
            if cand not in NAME_STOPWORDS:
                return cand.title()
    return None


def find_customer(conn, text: str) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    customers = [dict(r) for r in conn.execute("SELECT * FROM customers").fetchall()]
    bike_hint = extract_bike_number(text)

    if bike_hint:
        bike_digits = re.search(r"\d{3,4}", bike_hint)
        for c in customers:
            if bike_hint.lower() in c["bike_number"].lower() or (
                bike_digits and bike_digits.group(0) in c["bike_number"]
            ):
                return c, [c]

    matches = [c for c in customers if re.search(rf"\b{re.escape(c['name'].lower())}\b", text.lower())]
    if len(matches) == 1:
        return matches[0], matches
    if len(matches) > 1:
        return None, matches
    return None, []


def create_new_customer(conn, name: str, bike_hint: Optional[str]) -> Dict[str, Any]:
    count = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()["cnt"]
    base_bike = bike_hint or f"Bike #{count + 1}"
    bike_no = base_bike
    suffix = 2
    while conn.execute("SELECT 1 FROM customers WHERE bike_number = ?", (bike_no,)).fetchone():
        bike_no = f"{base_bike}-{suffix}"
        suffix += 1
    conn.execute(
        "INSERT INTO customers (name, bike_number, phone) VALUES (?, ?, ?)",
        (name, bike_no, "+91-9000000000"),
    )
    cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()
    return {"id": cid, "name": name, "bike_number": bike_no, "phone": "+91-9000000000"}


def _handle_interactive_teach(
    conn,
    raw_text: str,
    normalized: str,
    inventory_rows: List[Dict[str, Any]],
    teach_context: Dict[str, Any],
) -> Dict[str, Any]:
    step = teach_context.get("step")
    phrase = (teach_context.get("phrase") or "").strip().lower()

    if NO_RE.search(normalized) and step in ("confirm_record", "ask_phrase", "ask_target"):
        return {
            "status": "ok",
            "intent": "teach_cancelled",
            "active_panel": "control",
            "teach_context": None,
            "spoken_reply": "Theek hai Ustaad, chhod diya. Aage boliye.",
            "alerts": [{"type": "info", "text": "Voice learning cancelled."}],
            "state": get_full_state(),
        }

    if step == "confirm_record":
        if YES_RE.search(normalized):
            return {
                "status": "teach_ask_target",
                "intent": "teach_ask_target",
                "active_panel": "accent",
                "teach_context": {"step": "ask_target", "phrase": phrase},
                "spoken_reply": (
                    f"Badhiya! '{phrase}' ka matlab kya hona chahiye? "
                    "Koi part, tool, ya action boliye—jaise Motul Oil, band karo, ya shift band."
                ),
                "alerts": [{"type": "info", "text": f"Recording '{phrase}' — speak what it means."}],
                "state": get_full_state(),
            }
        step = "ask_target"

    if step == "ask_phrase":
        new_phrase = raw_text.strip().lower()
        return {
            "status": "teach_ask_target",
            "intent": "teach_ask_target",
            "active_panel": "accent",
            "teach_context": {"step": "ask_target", "phrase": new_phrase},
            "spoken_reply": (
                f"Theek hai, maine '{new_phrase}' suna. "
                "Ab boliye iska matlab kya hona chahiye? Jaise Motul Oil, Small MRF Tire, band karo, ya shift band."
            ),
            "alerts": [{"type": "info", "text": f"New phrase: '{new_phrase}' — now speak its meaning."}],
            "state": get_full_state(),
        }

    matched_item, _ = match_inventory_item(normalized, inventory_rows)
    tool_hit = detect_tool_name(normalized)

    if STOP_SHIFT_RE.search(normalized):
        canonical, target_type = "shift band", "command"
    elif CLOSE_RE.search(normalized):
        canonical, target_type = "band karo", "command"
    elif ANALYTICS_RE.search(normalized):
        canonical, target_type = "aaj ka profit dikhao", "command"
    elif matched_item:
        canonical, target_type = matched_item["name"], "inventory"
    elif tool_hit:
        canonical, target_type = tool_hit, "tool"
    else:
        canonical, target_type = normalized or raw_text.strip(), "command"

    conn.execute(
        "INSERT OR REPLACE INTO accent_profile (spoken_phrase, mapped_canonical, target_type) VALUES (?, ?, ?)",
        (phrase, canonical, target_type),
    )
    conn.commit()
    return {
        "status": "ok",
        "intent": "save_accent",
        "active_panel": "accent",
        "teach_context": None,
        "spoken_reply": (
            f"Shabaash! Seekh liya. Ab jab bhi aap '{phrase}' bolenge, "
            f"main '{canonical}' samjhunga."
        ),
        "alerts": [{"type": "success", "text": f"Learned: '{phrase}' -> {canonical} ({target_type})"}],
        "state": get_full_state(),
    }


def process_voice_command(
    raw_text: str,
    simulate_noise: bool = False,
    noise_confirmed: bool = False,
    input_mode: str = "voice",
    teach_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    init_db(force_reset=False)
    stripped_text, woke = strip_wake_word(raw_text)

    if woke and not stripped_text and not teach_context:
        return {
            "status": "wake_ack",
            "intent": "wake_ack",
            "active_panel": "control",
            "spoken_reply": "Ji Ustaad, boliye! Main sun raha hoon.",
            "alerts": [{"type": "success", "text": "Wake Word Activated: Hey Ustaad"}],
            "state": get_full_state(),
        }

    command_text = stripped_text or raw_text.strip()
    now_iso = datetime.now().isoformat(timespec="seconds")

    conn = get_conn()
    try:
        accent_map = load_accent_map(conn)
        normalized = normalize_hinglish(command_text, accent_map)
        inventory_rows = [
            dict(r) for r in conn.execute("SELECT * FROM sellable_inventory").fetchall()
        ]

        # 0A. Continue interactive voice learning
        if teach_context and teach_context.get("step"):
            return _handle_interactive_teach(
                conn, command_text, normalized, inventory_rows, teach_context
            )

        # 0B. Start interactive voice learning ("Kuch naya sikho")
        if TEACH_START_RE.search(normalized):
            return {
                "status": "teach_ask_phrase",
                "intent": "teach_ask_phrase",
                "active_panel": "accent",
                "teach_context": {"step": "ask_phrase"},
                "spoken_reply": (
                    "Ji Ustaad! Naya command ya accent seekhne ke liye taiyaar hoon. "
                    "Aap kya bolenge? Woh naya shabd ya command boliye."
                ),
                "alerts": [{"type": "info", "text": "Interactive Voice Learning: Speak your new phrase."}],
                "state": get_full_state(),
            }

        # 0C. Hands-Free Shift Pause ("Shift band kar do" / "Shiv band kar do")
        if STOP_SHIFT_RE.search(normalized):
            return {
                "status": "stop_shift",
                "intent": "stop_shift",
                "active_panel": "control",
                "spoken_reply": "Theek hai Ustaad, shift pause kar di hai. Jab zaroorat ho Start Shift dabaiye.",
                "alerts": [{"type": "info", "text": "Shift paused by voice command."}],
                "state": get_full_state(),
            }

        # 1. One-shot Accent Teaching ("save <phrase> as <target>")
        teach_match = re.search(r"save\s+(.+?)\s+as\s+(.+)", command_text, re.I)
        if teach_match:
            spoken = teach_match.group(1).strip().lower()
            canonical = teach_match.group(2).strip()
            target_type = "tool" if detect_tool_name(canonical) else (
                "command" if any(k in canonical.lower() for k in ["band", "profit", "shift", "close"]) else "inventory"
            )
            conn.execute(
                "INSERT OR REPLACE INTO accent_profile (spoken_phrase, mapped_canonical, target_type) VALUES (?, ?, ?)",
                (spoken, canonical, target_type),
            )
            conn.commit()
            return {
                "status": "ok",
                "intent": "save_accent",
                "active_panel": "accent",
                "spoken_reply": f"Saved custom mapping: '{spoken}' will now trigger {canonical}.",
                "alerts": [{"type": "success", "text": f"Saved: '{spoken}' -> {canonical}"}],
                "state": get_full_state(),
            }

        # 2. Garage Noise Guard (ONLY on voice input when loud/low-confidence — never on text)
        nums = extract_numbers(normalized)
        price_candidates = [n for n in nums if n >= 50 and n not in (4412, 8810, 1904, 7701)]
        if (
            input_mode == "voice"
            and simulate_noise
            and not noise_confirmed
            and price_candidates
            and not ANALYTICS_RE.search(normalized)
        ):
            suspected = int(price_candidates[-1])
            alt_value = suspected + 1000 if suspected >= 1000 else suspected + 100
            return {
                "status": "confirm_noise",
                "intent": "noise_clarification",
                "active_panel": "control",
                "original_text": command_text,
                "suspected_value": suspected,
                "options": [suspected, alt_value],
                "spoken_reply": (
                    f"Loud garage noise detected. Did you say {suspected} rupees or {alt_value} rupees? "
                    "Say or tap the right amount to confirm."
                ),
                "alerts": [
                    {"type": "warning", "text": f"Noise Guard paused write: verify ₹{suspected} vs ₹{alt_value}"}
                ],
                "state": get_full_state(),
            }

        # 3. End-of-Day & Single-Person Analytics
        if (
            ANALYTICS_RE.search(normalized)
            and "bill kholo" not in normalized
            and "lagao" not in normalized
            and "likho" not in normalized
        ):
            person_hit = None
            for row in conn.execute("SELECT name FROM customers").fetchall():
                if re.search(rf"\b{re.escape(row['name'].lower())}\b", normalized):
                    person_hit = row["name"]
                    break
            if not person_hit:
                for row in conn.execute("SELECT vendor_name FROM vendor_logs").fetchall():
                    if row["vendor_name"].lower() in normalized or "gupta" in normalized:
                        person_hit = row["vendor_name"]
                        break

            state = get_full_state(person_filter=person_hit)
            day = state["analytics"]["day"]
            month = state["analytics"]["month"]
            sel = state["analytics"]["selected_person"]

            parts = [
                f"Showing on screen. Today's gross sales are {int(day['gross_sales'])} rupees, "
                f"piece profit is {int(day['piece_profit'])}, piece loss is {int(day['piece_loss'])}, "
                f"labor is {int(day['labor_earned'])}, and tool expenses are {int(day['tool_expenses'])}, "
                f"leaving today's net balance at {int(day['net_profit'])} rupees.",
                f"This month's net profit is {int(month['net_profit'])} rupees.",
            ]
            if sel:
                if sel["role"] == "Customer":
                    parts.append(
                        f"Lifetime net profit from customer {sel['name']} is {int(sel['net_profit'])} rupees."
                    )
                else:
                    parts.append(
                        f"Total stock purchased from vendor {sel['name']} is {int(sel['total_purchased'])} rupees."
                    )

            return {
                "status": "ok",
                "intent": "analytics",
                "active_panel": "analytics",
                "spoken_reply": " ".join(parts),
                "alerts": [{"type": "info", "text": "Analytics displayed and announced aloud."}],
                "state": state,
            }

        # 4. Checkout / Close Job Card
        if CLOSE_RE.search(normalized):
            customer, collisions = find_customer(conn, normalized)
            if not customer and len(collisions) > 1:
                names = " or ".join(f"{c['name']} with {c['bike_number']}" for c in collisions)
                return {
                    "status": "clarify_customer",
                    "intent": "clarify_customer",
                    "active_panel": "jobs",
                    "collisions": collisions,
                    "original_text": command_text,
                    "spoken_reply": f"I found multiple matching profiles: {names}. Which one should I close?",
                    "alerts": [{"type": "warning", "text": "Duplicate name — say or tap the exact bike."}],
                    "state": get_full_state(),
                }

            if customer:
                card = conn.execute(
                    "SELECT * FROM job_cards WHERE bike_number = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
                    (customer["bike_number"],),
                ).fetchone()
            else:
                card = conn.execute(
                    "SELECT * FROM job_cards WHERE status = 'open' ORDER BY id DESC LIMIT 1"
                ).fetchone()

            if not card:
                return {
                    "status": "error",
                    "intent": "checkout",
                    "active_panel": "jobs",
                    "spoken_reply": "No open job card found to close. Open a customer bill first.",
                    "alerts": [{"type": "warning", "text": "No open job card found."}],
                    "state": get_full_state(),
                }

            labor_nums = [n for n in nums if n < 10000 and str(int(n)) not in card["bike_number"]]
            labor_fee = labor_nums[-1] if labor_nums else 0.0
            new_total = round(card["total_bill"] + labor_fee, 2)

            conn.execute(
                "UPDATE job_cards SET status = 'closed', labor_charge = ?, total_bill = ? WHERE id = ?",
                (labor_fee, new_total, card["id"]),
            )
            conn.commit()
            items = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM job_items WHERE job_card_id = ?", (card["id"],)
                ).fetchall()
            ]
            cust_row = conn.execute(
                "SELECT phone FROM customers WHERE id = ?", (card["customer_id"],)
            ).fetchone()

            receipt = {
                "customer_name": card["customer_name"],
                "bike_number": card["bike_number"],
                "phone": cust_row["phone"] if cust_row else "+91-9876543210",
                "items": items,
                "labor_charge": labor_fee,
                "total_bill": new_total,
                "upi_link": f"upi://pay?pa=ustaadgarage@upi&pn=UstaadGarage&am={int(new_total)}&cu=INR",
            }
            return {
                "status": "ok",
                "intent": "checkout",
                "active_panel": "jobs",
                "whatsapp_receipt": receipt,
                "spoken_reply": (
                    f"Closed {card['bike_number']} for {card['customer_name']} at {int(new_total)} rupees "
                    f"including {int(labor_fee)} rupees labor. WhatsApp UPI receipt sent."
                ),
                "alerts": [{"type": "success", "text": f"Closed {card['bike_number']} · Total ₹{int(new_total)}"}],
                "state": get_full_state(),
            }

        # 5. B2B Inbound Restock vs. Non-Sellable Working Shop Tools
        is_b2b = (
            bool(VENDOR_RE.search(normalized))
            and "bill kholo" not in normalized
            and "lagao" not in normalized
            and "likho" not in normalized
        )
        if is_b2b:
            clauses = re.split(r"\b(?:aur|and)\b|[,.]", normalized)
            vendor_match = re.search(
                r"([a-z]+(?:\s+spares|\s+distributors|\s+traders)?)\s+se\b", normalized
            )
            vendor_name = vendor_match.group(1).title() if vendor_match else "Local Wholesaler"

            spoken_parts: List[str] = []
            alerts: List[Dict[str, str]] = []

            for clause in [c.strip() for c in clauses if c.strip()]:
                c_nums = extract_numbers(clause)
                tool_name = detect_tool_name(clause)

                if tool_name and c_nums:
                    cost = c_nums[-1]
                    conn.execute(
                        "INSERT INTO working_shop_tools (tool_name, expense_cost, purchased_at) VALUES (?, ?, ?)",
                        (tool_name, cost, now_iso),
                    )
                    spoken_parts.append(
                        f"Logged {int(cost)} rupees for {tool_name} under non-sellable shop tools."
                    )
                    alerts.append({"type": "info", "text": f"Shop Tool Expense: {tool_name} (₹{int(cost)})"})
                    continue

                item, _ = match_inventory_item(clause, inventory_rows)
                if item and c_nums:
                    if len(c_nums) >= 2:
                        qty = int(min(c_nums[0], 500))
                        total_cost = c_nums[-1]
                        unit_cost = round(total_cost / max(qty, 1), 2)
                    else:
                        qty = 1
                        total_cost = c_nums[0]
                        unit_cost = total_cost

                    conn.execute(
                        "UPDATE sellable_inventory SET stock_qty = stock_qty + ?, unit_cost = ? WHERE id = ?",
                        (qty, unit_cost, item["id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO vendor_logs (vendor_name, item_name, qty, unit_cost, total_paid, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (vendor_name, item["name"], qty, unit_cost, total_cost, now_iso),
                    )
                    spoken_parts.append(
                        f"Stocked {qty} {item['name']} from {vendor_name} at {int(unit_cost)} rupees unit cost."
                    )
                    alerts.append({"type": "success", "text": f"+{qty} {item['name']} @ ₹{int(unit_cost)}/unit"})

            conn.commit()
            if spoken_parts:
                return {
                    "status": "ok",
                    "intent": "b2b_inbound",
                    "active_panel": "inventory",
                    "spoken_reply": " ".join(spoken_parts),
                    "alerts": alerts,
                    "state": get_full_state(),
                }

        # 6. B2C Customer Billing, New Customer Khata Creation & Tool-Sale Blocker
        customer, collisions = find_customer(conn, normalized)
        newly_created_customer = False
        if not customer and len(collisions) > 1:
            names = " or ".join(f"{c['name']} with {c['bike_number']}" for c in collisions)
            return {
                "status": "clarify_customer",
                "intent": "clarify_customer",
                "active_panel": "jobs",
                "collisions": collisions,
                "original_text": command_text,
                "spoken_reply": f"I found two profiles for {collisions[0]['name']}: {names}. Which one should I bill?",
                "alerts": [{"type": "warning", "text": f"Duplicate name collision: {names}"}],
                "state": get_full_state(),
            }

        tool_blocked = detect_tool_name(normalized)
        if tool_blocked and BILLING_VERBS_RE.search(normalized):
            return {
                "status": "blocked",
                "intent": "tool_sale_blocked",
                "active_panel": "inventory",
                "spoken_reply": f"Blocked: {tool_blocked} is a working shop tool, not sellable inventory.",
                "alerts": [{"type": "danger", "text": f"Blocked sale of non-sellable tool: {tool_blocked}"}],
                "state": get_full_state(),
            }

        # Auto-create a brand new customer if user opens a khata for someone new
        if not customer:
            new_name = extract_new_customer_name(normalized)
            if new_name:
                customer = create_new_customer(conn, new_name, extract_bike_number(normalized))
                newly_created_customer = True

        if not customer:
            open_card = conn.execute(
                "SELECT * FROM job_cards WHERE status = 'open' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if open_card and not re.search(r"\b(?:naya|new)\s+(?:bill|khata)\b", normalized):
                card_id = open_card["id"]
                cust_name = open_card["customer_name"]
                bike_no = open_card["bike_number"]
            else:
                bike_no = extract_bike_number(normalized) or "Walk-In Bike"
                cust_name = "Walk-In Customer"
                conn.execute(
                    """
                    INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at)
                    VALUES (0, ?, ?, 'open', 0, 0, ?)
                    """,
                    (cust_name, bike_no, now_iso),
                )
                card_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        else:
            cust_name = customer["name"]
            bike_no = customer["bike_number"]
            existing = conn.execute(
                "SELECT * FROM job_cards WHERE bike_number = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
                (bike_no,),
            ).fetchone()
            if existing:
                card_id = existing["id"]
            else:
                conn.execute(
                    """
                    INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at)
                    VALUES (?, ?, ?, 'open', 0, 0, ?)
                    """,
                    (customer["id"], cust_name, bike_no, now_iso),
                )
                card_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        clauses = re.split(r"\b(?:aur|and)\b|[,.]", normalized)
        spoken_updates: List[str] = []
        alerts = []

        if newly_created_customer:
            alerts.append({"type": "info", "text": f"New Customer Created: {cust_name} ({bike_no})"})

        for clause in [c.strip() for c in clauses if c.strip()]:
            item, _ = match_inventory_item(clause, inventory_rows)
            if not item:
                continue

            c_nums = [n for n in extract_numbers(clause) if str(int(n)) not in bike_no]
            if len(c_nums) >= 2:
                qty = int(min(c_nums[0], 50))
                raw_price = c_nums[-1]
                sell_price = (
                    round(raw_price / qty, 2)
                    if qty > 1 and raw_price >= item["unit_cost"] * qty * 0.7
                    else raw_price
                )
            elif len(c_nums) == 1:
                qty = 1
                sell_price = c_nums[0]
            else:
                qty = 1
                sell_price = round(item["unit_cost"] * 1.2, 2)

            margin = round((sell_price - item["unit_cost"]) * qty, 2)
            conn.execute(
                "UPDATE sellable_inventory SET stock_qty = MAX(0, stock_qty - ?) WHERE id = ?",
                (qty, item["id"]),
            )
            conn.execute(
                """
                INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (card_id, item["name"], item["category"], qty, item["unit_cost"], sell_price, margin, now_iso),
            )
            conn.execute(
                "UPDATE job_cards SET total_bill = total_bill + ? WHERE id = ?",
                (sell_price * qty, card_id),
            )

            if margin < 0:
                spoken_updates.append(
                    f"Alert: {item['name']} billed at {int(sell_price)} rupees is a "
                    f"{int(abs(margin))}-rupee loss below your {int(item['unit_cost'])}-rupee cost."
                )
                alerts.append({"type": "danger", "text": f"PIECE LOSS: {item['name']} (-₹{int(abs(margin))})"})
            else:
                spoken_updates.append(
                    f"Added {qty} {item['name']} at {int(sell_price)} rupees with {int(margin)} rupees profit."
                )
                alerts.append({"type": "success", "text": f"+₹{int(margin)} Profit on {item['name']}"})

        if not spoken_updates and BILLING_VERBS_RE.search(normalized):
            charge_nums = [n for n in nums if n > 0 and str(int(n)) not in bike_no]
            if charge_nums:
                amt = charge_nums[-1]
                conn.execute(
                    """
                    INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at)
                    VALUES (?, 'General Service', 'Service', 1, 0, ?, ?, ?)
                    """,
                    (card_id, amt, amt, now_iso),
                )
                conn.execute(
                    "UPDATE job_cards SET total_bill = total_bill + ? WHERE id = ?",
                    (amt, card_id),
                )
                spoken_updates.append(
                    f"Added {int(amt)} rupees general service charge to {cust_name}'s {bike_no}."
                )
                alerts.append({"type": "success", "text": f"+₹{int(amt)} General Service ({bike_no})"})

        conn.commit()
        updated_card = conn.execute(
            "SELECT total_bill FROM job_cards WHERE id = ?", (card_id,)
        ).fetchone()

        if not spoken_updates:
            if newly_created_customer or re.search(r"\b(?:bill kholo|kholo|start bill|open bill|naya bill)\b", normalized):
                prefix = "Naya khata khul gaya: " if newly_created_customer else "Opened job card for "
                return {
                    "status": "ok",
                    "intent": "open_bill",
                    "active_panel": "jobs",
                    "spoken_reply": f"{prefix}{cust_name} ({bike_no}). Call out parts or charges to add.",
                    "alerts": alerts or [{"type": "info", "text": f"Opened bill: {cust_name} ({bike_no})"}],
                    "state": get_full_state(),
                }
            return {
                "status": "teach_confirm_record",
                "intent": "teach_confirm_record",
                "active_panel": "accent",
                "teach_context": {"step": "confirm_record", "phrase": command_text.lower()},
                "spoken_reply": (
                    f"Ustaad, maine '{command_text}' suna, par samjha nahi. "
                    "Kya main isko naye command ya accent ke roop mein record kar lun? Haan ya Naa boliye."
                ),
                "alerts": [{"type": "warning", "text": f"Unrecognized: '{command_text}' — Say 'Haan' to teach me!"}],
                "state": get_full_state(),
            }

        prefix = f"Naya khata khul gaya for {cust_name} ({bike_no}). " if newly_created_customer else ""
        spoken_updates.append(
            f"{cust_name}'s running bill for {bike_no} is {int(updated_card['total_bill'])} rupees."
        )
        return {
            "status": "ok",
            "intent": "b2c_billing",
            "active_panel": "jobs",
            "spoken_reply": prefix + " ".join(spoken_updates),
            "alerts": alerts,
            "state": get_full_state(),
        }
    finally:
        conn.close()

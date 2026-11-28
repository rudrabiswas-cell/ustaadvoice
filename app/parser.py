import difflib
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.database import get_conn, get_full_state, init_db

_LAST_CMD_TIME: float = 0.0

HINDI_NUMBERS = {
    "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4",
    "paanch": "5", "panch": "5", "chhe": "6", "saat": "7", "aath": "8",
    "nau": "9", "das": "10", "bees": "20", "pachaas": "50",
    "sau": "100", "hazar": "1000", "hazaar": "1000", "hajar": "1000", "thousand": "1000",
}

DEVANAGARI_MAP = {
    "बंद कर दो": "band karo", "बन कर दो": "band karo", "बंद करो": "band karo", "बंद": "band",
    "खाता": "khata", "खाते": "khata", "बिल": "bill",
    "शिफ्ट": "shift", "सिफ्ट": "shift", "शिव": "shift",
    "कुछ नया": "kuch naya", "नया": "naya", "सीखिए": "sikhiye", "सीखो": "sikho", "सिखाओ": "sikhao",
    "हाँ": "haan", "हां": "haan", "नहीं": "nahi", "छोड़ो": "chhodo",
    "आज का": "aaj ka", "आज": "aaj", "महीने का": "mahine", "महीने": "mahine",
    "हिसाब": "hisaab", "दिखाओ": "dikhao", "बताओ": "batao", "पढ़ो": "padho",
    "प्रॉफिट": "profit", "मुनाफा": "profit", "लॉस": "loss", "नुकसान": "loss",
    "हटाओ": "hatao", "हटा दो": "hatao", "निकालो": "nikalo", "गलती": "galti", "गलत": "galat", "वापस": "reverse",
    "वेंडर": "vendor", "कहाँ से": "kahan se", "कहां से": "kahan se", "किससे": "kisse",
    "इन्वेंटरी": "inventory", "स्टॉक": "stock", "सामान": "saman", "कम": "kam", "बचा": "bacha", "रेट": "rate",
    "मैनुअल": "manual", "ट्यूटोरियल": "tutorial", "मदद": "help",
    "टूल": "tool", "औजार": "tool", "बेचने": "bechne",
    "छोटा": "chota", "बड़ा": "bada", "ट्रैक्टर": "tractor", "क्लच": "clutch", "ब्रेक": "brake", "शू": "shoe", "तार": "wire",
    "किसका": "kiska", "किस किस": "kis kis", "खुला": "khula", "खुले": "khule",
    "रमेश": "ramesh", "सुरेश": "suresh", "विक्रम": "vikram", "गुप्ता": "gupta",
    "पलसार": "pulsar", "पल्सर": "pulsar", "स्प्लेंडर": "splendor", "एक्टिवा": "activa", "बुलेट": "bullet",
    "टायर": "tire", "मोबिल": "mobil", "ऑयल": "oil", "तेल": "oil", "पाना": "pana", "रिंच": "wrench",
    "लेबर": "labor", "मजदूरी": "labor", "खोलो": "kholo", "लगाओ": "lagao", "डालो": "daalo",
    "लिखो": "likho", "जोड़ो": "jodo", "आया": "aaya", "लिया": "liya", "खरीदा": "kharida",
    "हजार": "1000", "हज़ार": "1000", "सौ": "100",
    "रुपये": "rupees", "रुपए": "rupees", "और": "aur", "से": "se", "में": "mein", "का": "ka", "के": "ke", "की": "ki",
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "दस": "10",
}

SHORTHAND_PATTERNS = [
    (re.compile(r"\b(?:chhota|chota|small)\s+(?:mrf\s+)?(?:tire|tyre|tayar|taayar)\b", re.I), "small mrf tire"),
    (re.compile(r"\b(?:bada|bara|big|rear)\s+(?:rear\s+)?(?:tire|tyre|tayar|taayar)\b", re.I), "big rear tire"),
    (re.compile(r"\b(?:tractor|traktar)\s+(?:tire|tyre|tayar|taayar)\b", re.I), "tractor tire"),
    (re.compile(r"\b(?:motul|motal)\s+(?:engine\s+)?(?:oil|mobil)\b", re.I), "motul engine oil"),
    (re.compile(r"\bcastrol\s+(?:engine\s+)?(?:oil|mobil)\b", re.I), "castrol oil"),
    (re.compile(r"\b(?:clutch|klach)\s+(?:wire|taar|tar)\b", re.I), "clutch wire"),
    (re.compile(r"\b(?:brake|break)\s+(?:shoe|show|shu|su|shoo)\b", re.I), "brake shoe"),
]

TOOL_KEYWORDS = [
    "wrench set", "wrench", "pana", "paana", "spanner", "jack",
    "hammer", "hathoda", "compressor", "screwdriver", "pechkas", "plier", "tool",
]

NAME_STOPWORDS = {
    "aaj", "mahine", "dukaan", "mera", "tera", "uska", "ek", "do", "naya", "new",
    "bill", "khata", "account", "shift", "shiv", "small", "big", "tractor", "motul",
    "castrol", "tire", "tyre", "tayar", "oil", "mobil", "wrench", "pana", "clutch", "brake",
    "pulsar", "splendor", "activa", "bullet", "apache", "shine", "honda", "bike",
    "kholo", "open", "start", "band", "karo", "profit", "loss", "hisaab", "for", "ka", "ke", "ki",
    "item", "saman", "piece", "pieces", "stock", "inventory", "labor", "labour",
}

WAKE_WORD_RE = re.compile(r"^(?:hey|oye|hello|hi|ok|okay|suno|sun|हे|ओए)?\s*(?:ustaad|ustad|ustadh|उस्ताद)\b[\s,!.:-]*", re.I)
TEACH_START_RE = re.compile(r"\b(?:kuch naya|naya command|naya shabd|sikhiye|sikho|seekho|sikhao|teach me|learn new)\b", re.I)
YES_RE = re.compile(r"\b(?:haan|han|yes|yeah|ok|okay|kar lo|record|ji|theek)\b", re.I)
NO_RE = re.compile(r"\b(?:na|naa|no|nahi|nahin|cancel|chhodo|mat|rehne do)\b", re.I)
STOP_SHIFT_RE = re.compile(r"\b(?:(?:shift|shiv|shif|mic)\s+(?:band|ban|bad|close|stop|pause)|(?:stop|pause)\s+(?:shift|listening))\b", re.I)
TUTORIAL_RE = re.compile(r"\b(?:tutorial|help|madad|kaise chalaye|guide|commands batao)\b", re.I)
MANUAL_RE = re.compile(r"\b(?:manual mode|manual|edit inventory|edit catalog|temp names|naam theek)\b", re.I)
REVERSE_RE = re.compile(r"\b(?:undo|reverse|hatao|hata do|nikalo|remove|delete|galti|galat|galati|mistake|wapas)\b", re.I)
VENDOR_ASK_RE = re.compile(r"\b(?:kis vendor|kahan se|kisse|which vendor|from which|b2b source|kisne diya)\b", re.I)
BILL_INSPECT_RE = re.compile(r"\b(?:kya kya laga|kya laga|bill padho|khata padho|items in|pieces used|bill mein kya)\b", re.I)
OPEN_BILLS_RE = re.compile(
    r"\b(?:kis\s*kis|kiska\s*kiska|kiska\s+(?:khata|bill)\s+(?:khula|kula|khola)|open\s+bills?|open\s+khatas?|kitne\s+(?:bill|khate?)\s+(?:khule|kule|khula)|(?:bill|khata)\s+(?:khula|kula|khule)\s+hai)\b",
    re.I,
)
INVENTORY_ASK_RE = re.compile(r"\b(?:inventory|stock|catalog|kitna bacha|rate batao|kam stock|low stock|saman dikhao)\b", re.I)
NEW_ITEM_RE = re.compile(r"\b(?:naya item|new item|naya saman|catalog mein jodo|add item)\b", re.I)
VENDOR_INBOUND_RE = re.compile(r"\b(?:se|from|aaya|received|restock|kharida|bought|liya|spares|distributors)\b", re.I)
ANALYTICS_RE = re.compile(r"\b(?:hisaab|hisab|profit|loss|summary|mahine|aaj ka|kitna kamaya)\b", re.I)
LABOR_RE = re.compile(r"\b(?:labor|labour|majduri|service charge)\b", re.I)
BILLING_VERBS_RE = re.compile(r"\b(?:bill|khata|kholo|lagao|add|becho|charge|daalo|dalo|jodo|likho)\b", re.I)


def strip_wake_word(text: str) -> Tuple[str, bool]:
    cleaned = text.strip()
    if WAKE_WORD_RE.match(cleaned):
        return WAKE_WORD_RE.sub("", cleaned, count=1).strip(), True
    return cleaned, False


def _apply_accent_map(text: str, accent_map: Dict[str, Tuple[str, str]]) -> str:
    if not accent_map or not text:
        return text

    # 1. Exact phrase replacement (longest first)
    pattern = re.compile("|".join(re.escape(p) for p in sorted(accent_map.keys(), key=len, reverse=True)))
    out = pattern.sub(lambda m: accent_map[m.group(0)][0].lower(), text)

    # 2. Fuzzy sliding-window replacement across ALL saved accents & custom commands
    words = out.split()
    for spoken, (canonical, target_type) in sorted(accent_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        s_words = spoken.split()
        n = len(s_words)
        if not n:
            continue

        # Full-sentence fuzzy match for multi-word custom commands (e.g., "abhi kiska kiska khata khola hai")
        if target_type == "command" or n >= 4:
            if difflib.SequenceMatcher(None, out, spoken).ratio() >= 0.74:
                return canonical.lower()

        # Sliding window for 1-3 word item/tool/short-command phrases inside any full sentence
        if len(words) >= n:
            best_i, best_r = -1, 0.0
            for i in range(len(words) - n + 1):
                chunk = " ".join(words[i : i + n])
                if chunk == canonical.lower():
                    continue
                r = difflib.SequenceMatcher(None, chunk, spoken).ratio()
                if r > best_r:
                    best_r, best_i = r, i
            threshold = 0.80 if n == 1 else 0.76
            if best_i >= 0 and best_r >= threshold:
                words = words[:best_i] + canonical.lower().split() + words[best_i + n :]
                out = " ".join(words)

    return out


def _clean_item_phrase_for_teaching(phrase: str) -> str:
    """Strips quantities and billing verbs so teaching '2 brake shu likho' saves 'brake shu'."""
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", phrase.lower())
    drop = ["ek", "do", "teen", "char", "paanch", "likho", "lagao", "dalo", "daalo", "jodo", "add", "karo", "mein", "ka", "ke", "ki"]
    for w in drop:
        cleaned = re.sub(rf"\b{w}\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) >= 3 else phrase.strip().lower()


def normalize_hinglish(text: str, accent_map: Dict[str, Tuple[str, str]]) -> str:
    cleaned = _apply_accent_map(text.lower().strip(), accent_map)
    for hi in sorted(DEVANAGARI_MAP.keys(), key=len, reverse=True):
        if hi in cleaned:
            cleaned = cleaned.replace(hi, f" {DEVANAGARI_MAP[hi]} ")

    cleaned = re.sub(r"\b(?:band|ban|bad)\s+kar\s*do\b", "band karo", cleaned)
    cleaned = re.sub(r"\b(?:band|ban|bad)\s+karo\b", "band karo", cleaned)
    cleaned = re.sub(r"(\d),(\d)", r"\1\2", cleaned)
    cleaned = re.sub(r"₹|\brs\.?\b|\brupaye\b|\brupees\b|\brupee\b", " ", cleaned)

    tokens = [HINDI_NUMBERS.get(tok, tok) for tok in cleaned.split()]
    merged: List[str] = []
    i = 0
    while i < len(tokens):
        if i + 1 < len(tokens) and tokens[i].isdigit() and int(tokens[i]) < 100 and tokens[i + 1] in ("100", "1000"):
            merged.append(str(int(tokens[i]) * int(tokens[i + 1])))
            i += 2
        else:
            merged.append(tokens[i])
            i += 1

    cleaned = " ".join(merged)
    for pat, repl in SHORTHAND_PATTERNS:
        cleaned = pat.sub(repl, cleaned)

    cleaned = _apply_accent_map(cleaned, accent_map)
    return re.sub(r"\s+", " ", cleaned).strip()


def load_accent_map(conn) -> Dict[str, Tuple[str, str]]:
    rows = conn.execute("SELECT spoken_phrase, mapped_canonical, target_type FROM accent_profile").fetchall()
    return {r["spoken_phrase"].lower(): (r["mapped_canonical"], r["target_type"]) for r in rows}


def match_inventory_item(text: str, inventory_rows: List[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], float]:
    lower = text.lower()
    for row in inventory_rows:
        if row["name"].lower() in lower:
            return row, 1.0
    best_item, best_score = None, 0.0
    words = [w for w in lower.split() if len(w) >= 2]
    candidates = [" ".join(words[i : i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)]
    for row in inventory_rows:
        rname = row["name"].lower()
        for cand in candidates:
            score = difflib.SequenceMatcher(None, cand, rname).ratio()
            if score > best_score:
                best_score, best_item = score, row
    return (best_item, best_score) if best_score >= 0.74 else (None, best_score)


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
    m = re.search(r"(pulsar|splendor|activa|bullet|apache|shine|honda|bike)\s*(\d{3,4})", text, re.I)
    if m:
        return f"{m.group(1).title()} {m.group(2)}"
    d = re.search(r"\b(\d{4})\b", text)
    return f"Bike {d.group(1)}" if d else None


def extract_new_customer_name(text: str) -> Optional[str]:
    patterns = [
        r"\b([a-z]{3,16})\s+(?:ka|ke|ki)\s+(?:naya\s+|new\s+)?(?:bill|khata|account|pulsar|splendor|activa|bullet|apache|shine|honda|bike)\b",
        r"\b(?:naya|new)\s+(?:bill|khata|customer)\s+(?:kholo\s+|open\s+)?(?:for\s+)?([a-z]{3,16})\b",
        r"\b(?:bill|khata)\s+kholo\s+([a-z]{3,16})\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m and m.group(1).lower() not in NAME_STOPWORDS:
            return m.group(1).title()
    return None


def extract_new_item_name(clause: str, vendor_name: str = "") -> Optional[str]:
    cleaned = clause.lower()
    if vendor_name:
        cleaned = cleaned.replace(vendor_name.lower(), " ")
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned)
    drop = [
        "naya item", "new item", "naya saman", "catalog mein", "jodo", "add karo", "add",
        "piece", "pieces", "pcs", "aaya", "aaye", "liya", "kharida", "received", "restock",
        "mein", "ka", "ke", "ki", "se", "from", "aur", "and", "ek", "per", "each", "rupees",
        "gupta", "sharma", "patel", "kisan", "spares", "distributors", "traders", "hazar", "hazaar", "sau",
    ]
    for w in drop:
        cleaned = re.sub(rf"\b{re.escape(w)}\b", " ", cleaned)
    cleaned = re.sub(r"[^a-z\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.title() if len(cleaned) >= 3 else None


def guess_category(name: str) -> str:
    low = name.lower()
    if any(k in low for k in ["oil", "mobil", "lube"]):
        return "Engine Oils"
    if any(k in low for k in ["tire", "tyre", "tube"]):
        return "Tires"
    return "Spare Parts"


def find_customer(conn, text: str) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    customers = [dict(r) for r in conn.execute("SELECT * FROM customers").fetchall()]
    bike_hint = extract_bike_number(text)
    if bike_hint:
        bike_digits = re.search(r"\d{3,4}", bike_hint)
        for c in customers:
            if bike_hint.lower() in c["bike_number"].lower() or (bike_digits and bike_digits.group(0) in c["bike_number"]):
                return c, [c]
    matches = [c for c in customers if re.search(rf"\b{re.escape(c['name'].lower())}\b", text.lower())]
    if len(matches) == 1:
        return matches[0], matches
    if len(matches) > 1:
        return None, matches
    return None, []


def create_temp_customer(conn, name: str, bike_hint: Optional[str]) -> Dict[str, Any]:
    count = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()["cnt"]
    base_bike = bike_hint or f"TempBike-{count + 1}"
    bike_no, suffix = base_bike, 2
    while conn.execute("SELECT 1 FROM customers WHERE bike_number = ?", (bike_no,)).fetchone():
        bike_no = f"{base_bike}-{suffix}"
        suffix += 1
    conn.execute("INSERT INTO customers (name, bike_number, phone, is_temp) VALUES (?, ?, ?, 1)", (name, bike_no, "+91-9000000000"))
    cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()
    return {"id": cid, "name": name, "bike_number": bike_no, "phone": "+91-9000000000", "is_temp": 1}


def _recalc_card_total(conn, card_id: int) -> float:
    parts_sum = conn.execute("SELECT COALESCE(SUM(selling_price * qty), 0) AS s FROM job_items WHERE job_card_id = ?", (card_id,)).fetchone()["s"]
    labor = conn.execute("SELECT labor_charge FROM job_cards WHERE id = ?", (card_id,)).fetchone()["labor_charge"]
    total = round(parts_sum + labor, 2)
    conn.execute("UPDATE job_cards SET total_bill = ? WHERE id = ?", (total, card_id))
    return total


def _reverse_b2b_entry(conn, log_row) -> Dict[str, Any]:
    used_after = conn.execute("SELECT 1 FROM job_items WHERE item_name = ? AND created_at >= ? LIMIT 1", (log_row["item_name"], log_row["created_at"])).fetchone()
    inv = conn.execute("SELECT * FROM sellable_inventory WHERE name = ?", (log_row["item_name"],)).fetchone()
    if used_after or (inv and inv["stock_qty"] < log_row["qty"]):
        return {"status": "blocked", "intent": "reverse_b2b_blocked", "ui_view": {"view": "b2b", "highlights": {"inv_red": [log_row["item_name"]]}}, "spoken_reply": f"Blocked: {log_row['item_name']} ka B2B stock reverse nahi ho sakta kyunki yeh customer bill mein use ho chuka hai.", "alerts": [{"type": "danger", "text": f"Cannot Reverse Used B2B Stock: {log_row['item_name']}"}], "state": get_full_state()}

    conn.execute("DELETE FROM vendor_logs WHERE id = ?", (log_row["id"],))
    removed_temp = False
    if inv:
        new_qty = inv["stock_qty"] - log_row["qty"]
        used_ever = conn.execute("SELECT 1 FROM job_items WHERE item_name = ? LIMIT 1", (inv["name"],)).fetchone()
        if inv["is_temp"] and new_qty <= 0 and not used_ever:
            conn.execute("DELETE FROM sellable_inventory WHERE id = ?", (inv["id"],))
            removed_temp = True
        else:
            conn.execute("UPDATE sellable_inventory SET stock_qty = MAX(0, ?) WHERE id = ?", (new_qty, inv["id"]))
    conn.commit()
    extra = " aur temporary item catalog se hata diya." if removed_temp else " aur inventory stock wapas kam kar diya."
    return {"status": "ok", "intent": "reverse_b2b", "ui_view": {"view": "b2b", "highlights": {"inv_red": [] if removed_temp else [log_row["item_name"]]}}, "spoken_reply": f"B2B entry reversed! {log_row['vendor_name']} se aaye {log_row['qty']} {log_row['item_name']} hata diye{extra}", "alerts": [{"type": "info", "text": f"Reversed B2B: {log_row['item_name']} (-{log_row['qty']})"}], "state": get_full_state()}


def _reverse_tool_entry(conn, tool_row) -> Dict[str, Any]:
    conn.execute("DELETE FROM working_shop_tools WHERE id = ?", (tool_row["id"],))
    conn.commit()
    return {"status": "ok", "intent": "reverse_tool", "ui_view": {"view": "b2b"}, "spoken_reply": f"Shop tool expense reversed! {tool_row['tool_name']} ({int(tool_row['expense_cost'])} rupees) hata diya gaya.", "alerts": [{"type": "info", "text": f"Reversed Tool: {tool_row['tool_name']}"}], "state": get_full_state()}


def _handle_interactive_step(conn, raw_text: str, normalized: str, inventory_rows: List[Dict[str, Any]], teach_context: Dict[str, Any]) -> Dict[str, Any]:
    step = teach_context.get("step")
    now_iso = datetime.now().isoformat(timespec="seconds")

    if step == "ask_item_type":
        queue = list(teach_context.get("queue") or [])
        if not queue:
            return {"status": "ok", "intent": "b2b_inbound", "teach_context": None, "ui_view": {"view": "b2b"}, "spoken_reply": "Sab items save ho gaye.", "alerts": [], "state": get_full_state()}

        current = queue.pop(0)
        is_tool = any(k in normalized for k in ["tool", "auzaar", "dukaan", "shop", "use", "khud"])
        green_items = list(teach_context.get("green_items") or [])
        alerts = list(teach_context.get("alerts") or [])

        if is_tool:
            conn.execute("INSERT INTO working_shop_tools (tool_name, expense_cost, purchased_at) VALUES (?, ?, ?)", (current["name"], current["total_cost"], now_iso))
            saved_msg = f"{current['name']} ko Working Shop Tool ({int(current['total_cost'])} rupees) mein save kar diya."
            alerts.append({"type": "info", "text": f"Shop Tool: {current['name']} (₹{int(current['total_cost'])})"})
        else:
            cat = guess_category(current["name"])
            conn.execute("INSERT OR IGNORE INTO sellable_inventory (name, category, stock_qty, unit_cost, is_temp) VALUES (?, ?, ?, ?, 1)", (current["name"], cat, current["qty"], current["unit_cost"]))
            conn.execute("INSERT INTO vendor_logs (vendor_name, item_name, qty, unit_cost, total_paid, created_at) VALUES (?, ?, ?, ?, ?, ?)", (current["vendor_name"], current["name"], current["qty"], current["unit_cost"], current["total_cost"], now_iso))
            green_items.append(current["name"])
            saved_msg = f"{current['name']} ko temporary Sellable Inventory mein add kar diya ({current['qty']} pieces @ {int(current['unit_cost'])} rupees)—aap isko abhi customer bill mein use kar sakte hain."
            alerts.append({"type": "success", "text": f"Temp Sellable: {current['name']} (+{current['qty']} @ ₹{int(current['unit_cost'])})"})

        conn.commit()
        if queue:
            nxt = queue[0]
            return {"status": "ask_item_type", "intent": "ask_item_type", "teach_context": {"step": "ask_item_type", "queue": queue, "green_items": green_items, "alerts": alerts}, "ui_view": {"view": "b2b", "highlights": {"inv_green": green_items}}, "spoken_reply": f"{saved_msg} Ab agla naya item '{nxt['name']}' — yeh tool hai ki bechne ke liye?", "alerts": alerts, "state": get_full_state()}
        return {"status": "ok", "intent": "b2b_inbound", "teach_context": None, "ui_view": {"view": "b2b", "highlights": {"inv_green": green_items}}, "spoken_reply": saved_msg, "alerts": alerts, "state": get_full_state()}

    phrase = (teach_context.get("phrase") or "").strip().lower()
    if NO_RE.search(normalized):
        return {"status": "ok", "intent": "teach_cancelled", "teach_context": None, "ui_view": {"view": "home"}, "spoken_reply": "Theek hai Ustaad, chhod diya. Aage boliye.", "alerts": [{"type": "info", "text": "Voice learning cancelled."}], "state": get_full_state()}

    if step == "confirm_record":
        if YES_RE.search(normalized):
            return {"status": "teach_ask_target", "intent": "teach_ask_target", "teach_context": {"step": "ask_target", "phrase": phrase}, "ui_view": {"view": "home"}, "spoken_reply": f"Badhiya! '{phrase}' ka matlab kya hona chahiye? Koi part, tool, ya command boliye.", "alerts": [{"type": "info", "text": f"Recording '{phrase}' — speak what it means."}], "state": get_full_state()}
        step = "ask_target"

    if step == "ask_phrase":
        new_phrase = raw_text.strip().lower()
        return {"status": "teach_ask_target", "intent": "teach_ask_target", "teach_context": {"step": "ask_target", "phrase": new_phrase}, "ui_view": {"view": "home"}, "spoken_reply": f"Maine '{new_phrase}' suna. Ab boliye iska matlab kya hona chahiye?", "alerts": [{"type": "info", "text": f"New phrase: '{new_phrase}' — speak its meaning."}], "state": get_full_state()}

    matched_item, _ = match_inventory_item(normalized, inventory_rows)
    tool_hit = detect_tool_name(normalized)
    if STOP_SHIFT_RE.search(normalized):
        canonical, target_type = "shift band", "command"
    elif "khata band" in normalized:
        canonical, target_type = "khata band karo", "command"
    elif "bill band" in normalized:
        canonical, target_type = "bill band karo", "command"
    elif OPEN_BILLS_RE.search(normalized):
        canonical, target_type = "open bills", "command"
    elif ANALYTICS_RE.search(normalized):
        canonical, target_type = "aaj ka profit dikhao", "command"
    elif matched_item:
        canonical, target_type = matched_item["name"], "inventory"
        # Strip numbers/verbs so "2 brake shu likho" saves "brake shu" -> "Brake Shoe"
        phrase = _clean_item_phrase_for_teaching(phrase)
    elif tool_hit:
        canonical, target_type = tool_hit, "tool"
        phrase = _clean_item_phrase_for_teaching(phrase)
    else:
        canonical, target_type = normalized or raw_text.strip(), "command"

    conn.execute("INSERT OR REPLACE INTO accent_profile (spoken_phrase, mapped_canonical, target_type) VALUES (?, ?, ?)", (phrase, canonical, target_type))
    conn.commit()
    return {"status": "ok", "intent": "save_accent", "teach_context": None, "ui_view": {"view": "home"}, "spoken_reply": f"Shabaash! Seekh liya. Ab '{phrase}' bolne par main '{canonical}' samjhunga.", "alerts": [{"type": "success", "text": f"Learned: '{phrase}' -> {canonical}"}], "state": get_full_state()}


def _with_pacing_reminder(res: Dict[str, Any], too_fast: bool) -> Dict[str, Any]:
    if too_fast and res.get("spoken_reply"):
        res["spoken_reply"] += " Ustaad, thoda dheere boliye—main AI hoon, aaram se bolne par bilkul sahi hisaab hoga."
        res.setdefault("alerts", []).append({"type": "warning", "text": "Tip: Go slow for 100% accurate AI recognition."})
    return res


def process_voice_command(
    raw_text: str,
    simulate_noise: bool = False,
    noise_confirmed: bool = False,
    input_mode: str = "voice",
    teach_context: Optional[Dict[str, Any]] = None,
    active_bill_id: Optional[int] = None,
) -> Dict[str, Any]:
    global _LAST_CMD_TIME
    init_db(force_reset=False)

    now_ts = time.time()
    too_fast = (input_mode == "voice") and ((now_ts - _LAST_CMD_TIME) < 1.8 or len(raw_text.split()) > 20)
    _LAST_CMD_TIME = now_ts

    stripped_text, woke = strip_wake_word(raw_text)
    if woke and not stripped_text and not teach_context:
        return {"status": "wake_ack", "intent": "wake_ack", "ui_view": None, "spoken_reply": "Ji Ustaad, boliye! Main sun raha hoon.", "alerts": [{"type": "success", "text": "Wake Word Activated: Hey Ustaad"}], "state": get_full_state()}

    command_text = stripped_text or raw_text.strip()
    now_iso = datetime.now().isoformat(timespec="seconds")

    conn = get_conn()
    try:
        accent_map = load_accent_map(conn)
        normalized = normalize_hinglish(command_text, accent_map)
        inventory_rows = [dict(r) for r in conn.execute("SELECT * FROM sellable_inventory").fetchall()]

        if teach_context and teach_context.get("step"):
            return _with_pacing_reminder(_handle_interactive_step(conn, command_text, normalized, inventory_rows, teach_context), too_fast)

        if TUTORIAL_RE.search(normalized):
            return {
                "status": "ok", "intent": "tutorial", "ui_view": {"view": "tutorial"},
                "spoken_reply": (
                    "Namaste Ustaad! Screen par saare commands ki list khul gayi hai. "
                    "Boliye 'Ramesh ka khata kholo' ya 'Ramesh ka bill kholo' parts aur labor dalne ke liye, "
                    "'bill band karo' doosri gaadi par jaane ke liye, aur 'khata band karo' final UPI bill ke liye. "
                    "Naye saman par main puchunga yeh tool hai ki bechne ke liye. "
                    "Thoda dheere aur saaf boliye—main AI hoon, aaram se bolne par bilkul sahi hisaab hoga."
                ),
                "alerts": [{"type": "info", "text": "Full Command Menu & Tutorial Opened"}],
                "state": get_full_state(),
            }

        if MANUAL_RE.search(normalized):
            return {"status": "ok", "intent": "manual_mode", "ui_view": {"view": "manual"}, "spoken_reply": "Manual mode khul gaya hai. Aap inventory, stock, aur temporary names yahan edit kar sakte hain.", "alerts": [{"type": "info", "text": "Manual Edit Mode Opened"}], "state": get_full_state()}

        if TEACH_START_RE.search(normalized):
            return {"status": "teach_ask_phrase", "intent": "teach_ask_phrase", "teach_context": {"step": "ask_phrase"}, "ui_view": None, "spoken_reply": "Ji Ustaad! Naya command ya accent seekhne ke liye taiyaar hoon. Aap kya bolenge?", "alerts": [{"type": "info", "text": "Voice Learning: Speak your new phrase."}], "state": get_full_state()}

        if STOP_SHIFT_RE.search(normalized):
            state = get_full_state()
            temp_count = len(state["temp_items"]) + len(state["temp_customers"])
            if temp_count > 0:
                return {"status": "stop_shift", "intent": "stop_shift", "ui_view": {"view": "manual"}, "spoken_reply": f"Shift pause ho gayi. Aaj {temp_count} naye temporary naam add hue hain—kripya Manual Mode mein unki spelling check kar lijiye.", "alerts": [{"type": "warning", "text": f"Shift Paused · {temp_count} Temp Names Need Review"}], "state": state}
            return {"status": "stop_shift", "intent": "stop_shift", "ui_view": {"view": "home"}, "spoken_reply": "Theek hai Ustaad, shift pause kar di hai. Jab zaroorat ho Start Shift dabaiye.", "alerts": [{"type": "info", "text": "Shift paused by voice command."}], "state": state}

        nums = extract_numbers(normalized)
        price_candidates = [n for n in nums if n >= 50 and n not in (4412, 8810, 1904, 7701)]
        if input_mode == "voice" and simulate_noise and not noise_confirmed and price_candidates and not ANALYTICS_RE.search(normalized):
            suspected = int(price_candidates[-1])
            alt_value = suspected + 1000 if suspected >= 1000 else suspected + 100
            return {"status": "confirm_noise", "intent": "noise_clarification", "original_text": command_text, "suspected_value": suspected, "options": [suspected, alt_value], "ui_view": None, "spoken_reply": f"Loud garage noise detected. Did you say {suspected} rupees or {alt_value} rupees?", "alerts": [{"type": "warning", "text": f"Noise Guard: verify ₹{suspected} vs ₹{alt_value}"}], "state": get_full_state()}

        if REVERSE_RE.search(normalized):
            explicit_b2b = any(k in normalized for k in ["b2b", "vendor", "stock", "inventory", "gupta", "sharma", "patel"])
            explicit_tool = bool(detect_tool_name(normalized))
            customer, collisions = find_customer(conn, normalized)

            if not explicit_b2b and not explicit_tool and not customer and len(collisions) > 1:
                names = " or ".join(f"{c['name']} ({c['bike_number']})" for c in collisions)
                return {"status": "clarify_customer", "intent": "clarify_customer", "collisions": collisions, "original_text": command_text, "ui_view": None, "spoken_reply": f"Kis bill se hatana hai: {names}?", "alerts": [{"type": "warning", "text": "Pick exact bike to reverse item."}], "state": get_full_state()}

            if explicit_tool:
                latest_tool = conn.execute("SELECT * FROM working_shop_tools ORDER BY id DESC LIMIT 1").fetchone()
                if latest_tool:
                    return _with_pacing_reminder(_reverse_tool_entry(conn, latest_tool), too_fast)

            if explicit_b2b:
                item_match, _ = match_inventory_item(normalized, inventory_rows)
                log_row = conn.execute("SELECT * FROM vendor_logs WHERE item_name = ? ORDER BY id DESC LIMIT 1", (item_match["name"],)).fetchone() if item_match else conn.execute("SELECT * FROM vendor_logs ORDER BY id DESC LIMIT 1").fetchone()
                if log_row:
                    return _with_pacing_reminder(_reverse_b2b_entry(conn, log_row), too_fast)

            if customer:
                target_card = conn.execute("SELECT * FROM job_cards WHERE bike_number = ? ORDER BY id DESC LIMIT 1", (customer["bike_number"],)).fetchone()
                if target_card:
                    if target_card["status"] == "closed":
                        return _with_pacing_reminder({"status": "blocked", "intent": "reverse_closed_blocked", "ui_view": {"view": "b2c_bill", "bill_id": target_card["id"]}, "spoken_reply": f"Blocked: {target_card['customer_name']} ka khata close ho chuka hai—closed khata mein reverse nahi ho sakta.", "alerts": [{"type": "danger", "text": "Cannot Reverse: Khata Already Closed"}], "state": get_full_state()}, too_fast)
                    item_match, _ = match_inventory_item(normalized, inventory_rows)
                    j_item = conn.execute("SELECT * FROM job_items WHERE job_card_id = ? AND item_name = ? ORDER BY id DESC LIMIT 1", (target_card["id"], item_match["name"])).fetchone() if item_match else conn.execute("SELECT * FROM job_items WHERE job_card_id = ? ORDER BY id DESC LIMIT 1", (target_card["id"],)).fetchone()
                    if j_item:
                        conn.execute("DELETE FROM job_items WHERE id = ?", (j_item["id"],))
                        conn.execute("UPDATE sellable_inventory SET stock_qty = stock_qty + ? WHERE name = ?", (j_item["qty"], j_item["item_name"]))
                        new_total = _recalc_card_total(conn, target_card["id"])
                        conn.commit()
                        return _with_pacing_reminder({"status": "ok", "intent": "reverse", "ui_view": {"view": "b2c_bill", "bill_id": target_card["id"], "highlights": {"inv_green": [j_item["item_name"]], "bill_red": [j_item["item_name"]]}}, "spoken_reply": f"Reversed! {j_item['qty']} {j_item['item_name']} ko {target_card['customer_name']} ke bill se hata diya. Naya total {int(new_total)} rupees hai.", "alerts": [{"type": "info", "text": f"Reversed {j_item['item_name']} · Stock Restored"}], "state": get_full_state()}, too_fast)

            latest_b2c = conn.execute("SELECT * FROM job_items ORDER BY created_at DESC, id DESC LIMIT 1").fetchone()
            latest_b2b = conn.execute("SELECT * FROM vendor_logs ORDER BY created_at DESC, id DESC LIMIT 1").fetchone()
            latest_tool = conn.execute("SELECT * FROM working_shop_tools ORDER BY purchased_at DESC, id DESC LIMIT 1").fetchone()
            candidates = []
            if latest_b2c:
                candidates.append((latest_b2c["created_at"], "b2c", latest_b2c))
            if latest_b2b:
                candidates.append((latest_b2b["created_at"], "b2b", latest_b2b))
            if latest_tool:
                candidates.append((latest_tool["purchased_at"], "tool", latest_tool))
            if not candidates:
                return {"status": "error", "intent": "reverse", "ui_view": {"view": "home"}, "spoken_reply": "Reverse karne ke liye koi recent entry nahi mili.", "alerts": [{"type": "warning", "text": "Nothing to undo."}], "state": get_full_state()}

            candidates.sort(key=lambda x: x[0], reverse=True)
            _, kind, row = candidates[0]
            if kind == "b2b":
                return _with_pacing_reminder(_reverse_b2b_entry(conn, row), too_fast)
            if kind == "tool":
                return _with_pacing_reminder(_reverse_tool_entry(conn, row), too_fast)

            card = conn.execute("SELECT * FROM job_cards WHERE id = ?", (row["job_card_id"],)).fetchone()
            if card["status"] == "closed":
                return _with_pacing_reminder({"status": "blocked", "intent": "reverse_closed_blocked", "ui_view": {"view": "b2c_bill", "bill_id": card["id"]}, "spoken_reply": f"Blocked: {card['customer_name']} ka khata close ho chuka hai—closed khata mein reverse nahi ho sakta.", "alerts": [{"type": "danger", "text": "Cannot Reverse: Khata Already Closed"}], "state": get_full_state()}, too_fast)

            conn.execute("DELETE FROM job_items WHERE id = ?", (row["id"],))
            conn.execute("UPDATE sellable_inventory SET stock_qty = stock_qty + ? WHERE name = ?", (row["qty"], row["item_name"]))
            new_total = _recalc_card_total(conn, card["id"])
            conn.commit()
            return _with_pacing_reminder({"status": "ok", "intent": "reverse", "ui_view": {"view": "b2c_bill", "bill_id": card["id"], "highlights": {"inv_green": [row["item_name"]], "bill_red": [row["item_name"]]}}, "spoken_reply": f"Reversed! {row['qty']} {row['item_name']} ko {card['customer_name']} ke bill se hata diya aur stock wapas jod diya. Naya total {int(new_total)} rupees hai.", "alerts": [{"type": "info", "text": f"Reversed {row['item_name']} · Stock Restored"}], "state": get_full_state()}, too_fast)

        if VENDOR_ASK_RE.search(normalized):
            item_match, _ = match_inventory_item(normalized, inventory_rows)
            if item_match:
                logs = conn.execute("SELECT * FROM vendor_logs WHERE item_name = ? ORDER BY id DESC LIMIT 3", (item_match["name"],)).fetchall()
                if logs:
                    top = logs[0]
                    return _with_pacing_reminder({"status": "ok", "intent": "vendor_lookup", "ui_view": {"view": "b2b", "highlights": {"inv_green": [item_match["name"]]}}, "spoken_reply": f"{item_match['name']} last time {top['vendor_name']} se aaya tha: {top['qty']} pieces at {int(top['unit_cost'])} rupees each on {top['created_at'][:10]}.", "alerts": [{"type": "info", "text": f"B2B Source: {top['vendor_name']} (@ ₹{int(top['unit_cost'])})"}], "state": get_full_state()}, too_fast)
            return _with_pacing_reminder({"status": "ok", "intent": "vendor_lookup", "ui_view": {"view": "b2b"}, "spoken_reply": "B2B vendor log aur inventory screen par khol diya hai.", "alerts": [{"type": "info", "text": "B2B Vendor Log Opened"}], "state": get_full_state()}, too_fast)

        if BILL_INSPECT_RE.search(normalized):
            customer, collisions = find_customer(conn, normalized)
            if not customer and len(collisions) > 1:
                names = " or ".join(f"{c['name']} ({c['bike_number']})" for c in collisions)
                return {"status": "clarify_customer", "intent": "clarify_customer", "collisions": collisions, "original_text": command_text, "ui_view": None, "spoken_reply": f"Kis ka bill padhna hai: {names}?", "alerts": [{"type": "warning", "text": "Pick exact bike."}], "state": get_full_state()}
            card = conn.execute("SELECT * FROM job_cards WHERE bike_number = ? ORDER BY id DESC LIMIT 1", (customer["bike_number"],)).fetchone() if customer else (conn.execute("SELECT * FROM job_cards WHERE id = ?", (active_bill_id,)).fetchone() if active_bill_id else None)
            if not card:
                return {"status": "error", "intent": "bill_inspect", "ui_view": {"view": "home"}, "spoken_reply": "Koi bill nahi mila. Pehle kisi customer ka khata kholiye.", "alerts": [{"type": "warning", "text": "No bill found."}], "state": get_full_state()}
            items = conn.execute("SELECT * FROM job_items WHERE job_card_id = ?", (card["id"],)).fetchall()
            desc = ", ".join(f"{i['qty']} {i['item_name']} ({int(i['selling_price'])} rupees)" for i in items) or "abhi koi part nahi laga hai"
            return _with_pacing_reminder({"status": "ok", "intent": "bill_inspect", "ui_view": {"view": "b2c_bill", "bill_id": card["id"]}, "spoken_reply": f"{card['customer_name']} ({card['bike_number']}) ke {card['status']} bill mein: {desc}. Labor {int(card['labor_charge'])} rupees, aur total {int(card['total_bill'])} rupees hai.", "alerts": [{"type": "info", "text": f"Bill Summary: {card['customer_name']} ({card['bike_number']})"}], "state": get_full_state()}, too_fast)

        if OPEN_BILLS_RE.search(normalized):
            open_cards = conn.execute("SELECT * FROM job_cards WHERE status = 'open' ORDER BY id DESC").fetchall()
            if not open_cards:
                return {"status": "ok", "intent": "open_bills", "ui_view": {"view": "home"}, "spoken_reply": "Abhi koi bhi khata khula nahi hai.", "alerts": [{"type": "info", "text": "0 Open Khatas"}], "state": get_full_state()}
            summary = ", ".join(f"{c['customer_name']} {c['bike_number']} ({int(c['total_bill'])} rupees)" for c in open_cards)
            return _with_pacing_reminder({"status": "ok", "intent": "open_bills", "ui_view": {"view": "b2c_bill", "bill_id": open_cards[0]["id"]}, "spoken_reply": f"Abhi {len(open_cards)} khate khule hain: {summary}.", "alerts": [{"type": "info", "text": f"{len(open_cards)} Open Khatas"}], "state": get_full_state()}, too_fast)

        if INVENTORY_ASK_RE.search(normalized) and not NEW_ITEM_RE.search(normalized) and not VENDOR_INBOUND_RE.search(normalized):
            item_match, _ = match_inventory_item(normalized, inventory_rows)
            if item_match:
                return _with_pacing_reminder({"status": "ok", "intent": "inventory_query", "ui_view": {"view": "inventory", "inventory_filter": "all", "highlights": {"inv_green": [item_match["name"]]}}, "spoken_reply": f"{item_match['name']} ke {item_match['stock_qty']} pieces stock mein hain, wholesale cost {int(item_match['unit_cost'])} rupees hai.", "alerts": [{"type": "info", "text": f"{item_match['name']}: {item_match['stock_qty']} left @ ₹{int(item_match['unit_cost'])}"}], "state": get_full_state()}, too_fast)
            if any(k in normalized for k in ["kam", "low"]):
                low_items = [i for i in inventory_rows if i["stock_qty"] <= 5]
                names = ", ".join(f"{i['name']} ({i['stock_qty']})" for i in low_items) or "koi item kam nahi hai"
                return _with_pacing_reminder({"status": "ok", "intent": "inventory_query", "ui_view": {"view": "inventory", "inventory_filter": "low"}, "spoken_reply": f"Low stock items dikha raha hoon: {names}.", "alerts": [{"type": "warning", "text": f"Low Stock View ({len(low_items)} items)"}], "state": get_full_state()}, too_fast)
            cat_filter = "Engine Oils" if ("oil" in normalized or "mobil" in normalized) else ("Tire" if ("tire" in normalized or "tyre" in normalized) else ("Spare Parts" if ("spare" in normalized or "part" in normalized) else "all"))
            return _with_pacing_reminder({"status": "ok", "intent": "inventory_query", "ui_view": {"view": "inventory", "inventory_filter": cat_filter}, "spoken_reply": f"{'Full' if cat_filter == 'all' else cat_filter} inventory screen par dikha raha hoon.", "alerts": [{"type": "info", "text": f"Inventory View: {cat_filter}"}], "state": get_full_state()}, too_fast)

        if ANALYTICS_RE.search(normalized) and not any(k in normalized for k in ["kholo", "lagao", "daalo", "likho"]):
            person_hit = next((r["name"] for r in conn.execute("SELECT name FROM customers").fetchall() if re.search(rf"\b{re.escape(r['name'].lower())}\b", normalized)), None)
            state = get_full_state(person_filter=person_hit)
            day, month, sel = state["analytics"]["day"], state["analytics"]["month"], state["analytics"]["selected_person"]
            if person_hit and sel:
                focus, reply = "person", f"{sel['name']} ka lifetime net profit {int(sel['net_profit'])} rupees hai (total billing {int(sel['total_billed'])} rupees)."
            elif "mahine" in normalized or "month" in normalized:
                focus, reply = "month", f"Is mahine ka net profit {int(month['net_profit'])} rupees hai, total sales {int(month['gross_sales'])} rupees."
            elif "piece" in normalized or "loss" in normalized:
                focus, reply = "pieces", f"Aaj ka piece profit {int(day['piece_profit'])} rupees aur piece loss {int(day['piece_loss'])} rupees hai."
            else:
                focus, reply = "day", f"Aaj ki total sales {int(day['gross_sales'])} rupees, piece profit {int(day['piece_profit'])}, piece loss {int(day['piece_loss'])}, labor {int(day['labor_earned'])}, aur net balance {int(day['net_profit'])} rupees hai."
            return _with_pacing_reminder({"status": "ok", "intent": "analytics", "ui_view": {"view": "profit", "profit_focus": focus, "person_name": person_hit}, "spoken_reply": reply, "alerts": [{"type": "info", "text": f"Profit View: {focus.upper()}"}], "state": state}, too_fast)

        if re.search(r"\bband karo\b|\bcheckout\b|\bfinalize\b", normalized):
            is_khata_close = bool(re.search(r"\b(?:khata|finalize|checkout)\b", normalized)) or bool(LABOR_RE.search(normalized))
            if not is_khata_close:
                return _with_pacing_reminder({"status": "ok", "intent": "minimize_bill", "ui_view": {"view": "home"}, "spoken_reply": "Bill screen se hata diya hai, par khata abhi khula hai. Ab aap doosri gaadi ka bill khol sakte hain.", "alerts": [{"type": "info", "text": "Bill View Closed (Khata Remains Open)"}], "state": get_full_state()}, too_fast)

            customer, collisions = find_customer(conn, normalized)
            if not customer and len(collisions) > 1:
                names = " or ".join(f"{c['name']} ({c['bike_number']})" for c in collisions)
                return {"status": "clarify_customer", "intent": "clarify_customer", "collisions": collisions, "original_text": command_text, "ui_view": None, "spoken_reply": f"Kaun sa khata band karna hai: {names}?", "alerts": [{"type": "warning", "text": "Duplicate name — pick exact bike."}], "state": get_full_state()}

            card = conn.execute("SELECT * FROM job_cards WHERE bike_number = ? AND status = 'open' ORDER BY id DESC LIMIT 1", (customer["bike_number"],)).fetchone() if customer else (conn.execute("SELECT * FROM job_cards WHERE id = ? AND status = 'open'", (active_bill_id,)).fetchone() if active_bill_id else None)
            if not card:
                card = conn.execute("SELECT * FROM job_cards WHERE status = 'open' ORDER BY id DESC LIMIT 1").fetchone()
            if not card:
                return {"status": "error", "intent": "checkout", "ui_view": {"view": "home"}, "spoken_reply": "Band karne ke liye koi khula khata nahi mila.", "alerts": [{"type": "warning", "text": "No open khata found."}], "state": get_full_state()}

            labor_nums = [n for n in nums if n < 10000 and str(int(n)) not in card["bike_number"]]
            added_labor = labor_nums[-1] if labor_nums else 0.0
            total_labor = round(card["labor_charge"] + added_labor, 2)
            conn.execute("UPDATE job_cards SET status = 'closed', labor_charge = ? WHERE id = ?", (total_labor, card["id"]))
            new_total = _recalc_card_total(conn, card["id"])
            conn.commit()
            items = [dict(r) for r in conn.execute("SELECT * FROM job_items WHERE job_card_id = ?", (card["id"],)).fetchall()]
            cust_row = conn.execute("SELECT phone FROM customers WHERE id = ?", (card["customer_id"],)).fetchone()
            receipt = {"customer_name": card["customer_name"], "bike_number": card["bike_number"], "phone": cust_row["phone"] if cust_row else "+91-9876543210", "items": items, "labor_charge": total_labor, "total_bill": new_total, "upi_link": f"upi://pay?pa=ustaadgarage@upi&pn=UstaadGarage&am={int(new_total)}&cu=INR"}
            return _with_pacing_reminder({"status": "ok", "intent": "checkout", "whatsapp_receipt": receipt, "ui_view": {"view": "b2c_bill", "bill_id": card["id"]}, "spoken_reply": f"{card['customer_name']} ({card['bike_number']}) ka khata finalize ho gaya. Total bill {int(new_total)} rupees (labor {int(total_labor)} rupees). Record save hai aur WhatsApp UPI receipt bhej di gayi hai.", "alerts": [{"type": "success", "text": f"Khata Closed: {card['customer_name']} · Total ₹{int(new_total)}"}], "state": get_full_state()}, too_fast)

        is_b2b = (bool(VENDOR_INBOUND_RE.search(normalized)) or bool(NEW_ITEM_RE.search(normalized))) and not any(k in normalized for k in ["bill kholo", "khata kholo", "lagao", "likho", "daalo", "dalo"])
        if is_b2b:
            clauses = re.split(r"\b(?:aur|and)\b|[,.]", normalized)
            vm = re.search(r"([a-z]+(?:\s+spares|\s+distributors|\s+traders)?)\s+se\b", normalized)
            vendor_name = vm.group(1).title() if vm else ("Gupta Spares" if "gupta" in normalized else "Local Wholesaler")
            spoken_parts, alerts, green_items, pending_new = [], [], [], []

            for clause in [c.strip() for c in clauses if c.strip()]:
                c_nums = extract_numbers(clause)
                tool_name = detect_tool_name(clause)
                if tool_name and c_nums:
                    cost = c_nums[-1]
                    conn.execute("INSERT INTO working_shop_tools (tool_name, expense_cost, purchased_at) VALUES (?, ?, ?)", (tool_name, cost, now_iso))
                    spoken_parts.append(f"Logged {int(cost)} rupees for {tool_name} under non-sellable shop tools.")
                    alerts.append({"type": "info", "text": f"Shop Tool Expense: {tool_name} (₹{int(cost)})"})
                    continue

                item, _ = match_inventory_item(clause, inventory_rows)
                if not item and c_nums:
                    new_item_name = extract_new_item_name(clause, vendor_name)
                    if new_item_name:
                        qty = int(min(c_nums[0], 500)) if len(c_nums) >= 2 else 1
                        total_cost = c_nums[-1]
                        unit_cost = round(total_cost / max(qty, 1), 2)
                        pending_new.append({"name": new_item_name, "qty": qty, "unit_cost": unit_cost, "total_cost": total_cost, "vendor_name": vendor_name})
                    continue

                if item and c_nums:
                    qty = int(min(c_nums[0], 500)) if len(c_nums) >= 2 else 1
                    total_cost = c_nums[-1]
                    unit_cost = round(total_cost / max(qty, 1), 2)
                    conn.execute("UPDATE sellable_inventory SET stock_qty = stock_qty + ?, unit_cost = ? WHERE id = ?", (qty, unit_cost, item["id"]))
                    conn.execute("INSERT INTO vendor_logs (vendor_name, item_name, qty, unit_cost, total_paid, created_at) VALUES (?, ?, ?, ?, ?, ?)", (vendor_name, item["name"], qty, unit_cost, total_cost, now_iso))
                    green_items.append(item["name"])
                    spoken_parts.append(f"Stocked {qty} {item['name']} from {vendor_name} at {int(unit_cost)} rupees each.")
                    alerts.append({"type": "success", "text": f"+{qty} {item['name']} @ ₹{int(unit_cost)}/unit"})

            conn.commit()
            if pending_new:
                first = pending_new[0]
                prefix = (" ".join(spoken_parts) + " ") if spoken_parts else ""
                return _with_pacing_reminder({"status": "ask_item_type", "intent": "ask_item_type", "teach_context": {"step": "ask_item_type", "queue": pending_new, "green_items": green_items, "alerts": alerts}, "ui_view": {"view": "b2b", "highlights": {"inv_green": green_items}}, "spoken_reply": f"{prefix}Naya item '{first['name']}' mila hai ({first['qty']} piece, {int(first['total_cost'])} rupees). Yeh tool hai ki bechne ke liye?", "alerts": alerts + [{"type": "warning", "text": f"Classify '{first['name']}': Tool or Sellable?"}], "state": get_full_state()}, too_fast)

            if spoken_parts:
                return _with_pacing_reminder({"status": "ok", "intent": "b2b_inbound", "ui_view": {"view": "b2b", "highlights": {"inv_green": green_items}}, "spoken_reply": " ".join(spoken_parts), "alerts": alerts, "state": get_full_state()}, too_fast)

        customer, collisions = find_customer(conn, normalized)
        newly_created = False
        if not customer and len(collisions) > 1:
            names = " or ".join(f"{c['name']} ({c['bike_number']})" for c in collisions)
            return {"status": "clarify_customer", "intent": "clarify_customer", "collisions": collisions, "original_text": command_text, "ui_view": None, "spoken_reply": f"Do profiles mile hain: {names}. Kaun sa kholna hai?", "alerts": [{"type": "warning", "text": f"Duplicate name: {names}"}], "state": get_full_state()}

        tool_blocked = detect_tool_name(normalized)
        if tool_blocked and BILLING_VERBS_RE.search(normalized):
            return _with_pacing_reminder({"status": "blocked", "intent": "tool_sale_blocked", "ui_view": {"view": "inventory", "inventory_filter": "all"}, "spoken_reply": f"Blocked: {tool_blocked} working shop tool hai, sellable inventory nahi.", "alerts": [{"type": "danger", "text": f"Blocked tool sale: {tool_blocked}"}], "state": get_full_state()}, too_fast)

        if not customer:
            new_name = extract_new_customer_name(normalized)
            if new_name:
                customer = create_temp_customer(conn, new_name, extract_bike_number(normalized))
                newly_created = True

        card_id, cust_name, bike_no = None, None, None
        if customer:
            cust_name, bike_no = customer["name"], customer["bike_number"]
            existing = conn.execute("SELECT * FROM job_cards WHERE bike_number = ? AND status = 'open' ORDER BY id DESC LIMIT 1", (bike_no,)).fetchone()
            if existing:
                card_id = existing["id"]
            else:
                conn.execute("INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at) VALUES (?, ?, ?, 'open', 0, 0, ?)", (customer["id"], cust_name, bike_no, now_iso))
                card_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        elif active_bill_id:
            existing = conn.execute("SELECT * FROM job_cards WHERE id = ? AND status = 'open'", (active_bill_id,)).fetchone()
            if existing:
                card_id, cust_name, bike_no = existing["id"], existing["customer_name"], existing["bike_number"]

        is_explicit_open = bool(re.search(r"\b(?:kholo|open|start)\b", normalized))
        if not card_id:
            if is_explicit_open and any(k in normalized for k in ["khata", "bill"]):
                bike_no = extract_bike_number(normalized) or "Walk-In Bike"
                cust_name = "Walk-In Customer"
                conn.execute("INSERT INTO job_cards (customer_id, customer_name, bike_number, status, labor_charge, total_bill, created_at) VALUES (0, ?, ?, 'open', 0, 0, ?)", (cust_name, bike_no, now_iso))
                card_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                return _with_pacing_reminder({"status": "teach_confirm_record", "intent": "teach_confirm_record", "teach_context": {"step": "confirm_record", "phrase": command_text.lower()}, "ui_view": None, "spoken_reply": f"Ustaad, maine '{command_text}' suna, par samjha nahi. Kya main isko naye command ya accent ke roop mein record kar lun? Haan ya Naa boliye.", "alerts": [{"type": "warning", "text": f"Unrecognized: '{command_text}' — Say 'Haan' to teach!"}], "state": get_full_state()}, too_fast)

        clauses = re.split(r"\b(?:aur|and)\b|[,.]", normalized)
        spoken_updates, alerts, added_items = [], [], []
        if newly_created:
            alerts.append({"type": "info", "text": f"New Temp Customer: {cust_name} ({bike_no})"})

        for clause in [c.strip() for c in clauses if c.strip()]:
            c_nums = [n for n in extract_numbers(clause) if str(int(n)) not in bike_no]
            if LABOR_RE.search(clause) and c_nums:
                l_amt = c_nums[-1]
                conn.execute("UPDATE job_cards SET labor_charge = labor_charge + ? WHERE id = ?", (l_amt, card_id))
                spoken_updates.append(f"Added {int(l_amt)} rupees labor to {cust_name}'s bill.")
                alerts.append({"type": "success", "text": f"+₹{int(l_amt)} Labor"})
                continue

            item, _ = match_inventory_item(clause, inventory_rows)
            if not item:
                continue

            if len(c_nums) >= 2:
                qty = int(min(c_nums[0], 50))
                raw_p = c_nums[-1]
                sell_price = round(raw_p / qty, 2) if qty > 1 and raw_p >= item["unit_cost"] * qty * 0.7 else raw_p
            elif len(c_nums) == 1:
                val = c_nums[0]
                if val <= 25 or val < item["unit_cost"] * 0.3:
                    qty = max(1, int(val))
                    sell_price = round(item["unit_cost"] * 1.2, 2)
                else:
                    qty = 1
                    sell_price = val
            else:
                qty, sell_price = 1, round(item["unit_cost"] * 1.2, 2)

            margin = round((sell_price - item["unit_cost"]) * qty, 2)
            conn.execute("UPDATE sellable_inventory SET stock_qty = MAX(0, stock_qty - ?) WHERE id = ?", (qty, item["id"]))
            conn.execute("INSERT INTO job_items (job_card_id, item_name, category, qty, unit_cost, selling_price, piece_margin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (card_id, item["name"], item["category"], qty, item["unit_cost"], sell_price, margin, now_iso))
            added_items.append(item["name"])
            if margin < 0:
                spoken_updates.append(f"Alert: {qty} {item['name']} at {int(sell_price)} rupees is a {int(abs(margin))}-rupee piece loss!")
                alerts.append({"type": "danger", "text": f"PIECE LOSS: {item['name']} (-₹{int(abs(margin))})"})
            else:
                spoken_updates.append(f"Added {qty} {item['name']} at {int(sell_price)} rupees each (+{int(margin)} profit).")
                alerts.append({"type": "success", "text": f"+{qty} {item['name']} (+₹{int(margin)} Profit)"})

        new_total = _recalc_card_total(conn, card_id)
        conn.commit()

        if not spoken_updates:
            if is_explicit_open or newly_created:
                prefix = "Naya temporary khata khul gaya: " if newly_created else "Bill khul gaya: "
                return _with_pacing_reminder({"status": "ok", "intent": "open_bill", "ui_view": {"view": "b2c_bill", "bill_id": card_id}, "spoken_reply": f"{prefix}{cust_name} ({bike_no}). Ab parts ya labor boliye.", "alerts": alerts or [{"type": "info", "text": f"Active Bill: {cust_name} ({bike_no})"}], "state": get_full_state()}, too_fast)
            return _with_pacing_reminder({"status": "teach_confirm_record", "intent": "teach_confirm_record", "teach_context": {"step": "confirm_record", "phrase": command_text.lower()}, "ui_view": None, "spoken_reply": f"Ustaad, maine '{command_text}' suna, par koi item samjha nahi. Kya main isko naye accent ke roop mein record kar lun? Haan ya Naa boliye.", "alerts": [{"type": "warning", "text": f"Unrecognized item: '{command_text}' — Say 'Haan' to teach!"}], "state": get_full_state()}, too_fast)

        spoken_updates.append(f"{cust_name} ({bike_no}) ka running total {int(new_total)} rupees hai.")
        return _with_pacing_reminder({"status": "ok", "intent": "b2c_billing", "ui_view": {"view": "b2c_bill", "bill_id": card_id, "highlights": {"bill_green": added_items, "inv_red": added_items}}, "spoken_reply": " ".join(spoken_updates), "alerts": alerts, "state": get_full_state()}, too_fast)
    finally:
        conn.close()

# finance.py
# Reads the bank statement (CSV or PDF) and does all the maths locally.
# The LLM never sees the raw file, only the small results from these functions.

import hashlib
import re
import urllib.parse
from collections import defaultdict

import reader

# keyword in the description -> (merchant, category)
MERCHANTS = {
    "SWIGGY": ("Swiggy", "Food"),
    "ZOMATO": ("Zomato", "Food"),
    "BIGBASKET": ("BigBasket", "Groceries"),
    "AMAZON": ("Amazon", "Shopping"),
    "MYNTRA": ("Myntra", "Shopping"),
    "UBER": ("Uber", "Transport"),
    "OLA": ("Ola", "Transport"),
    "IRCTC": ("IRCTC", "Travel"),
    "BESCOM": ("BESCOM", "Bills"),
    "AIRTEL": ("Airtel", "Bills"),
    "NETFLIX": ("Netflix", "Entertainment"),
    "BOOKMYSHOW": ("BookMyShow", "Entertainment"),
    "APOLLO": ("Apollo Pharmacy", "Health"),
    "RENT": ("Rent", "Rent"),
    "ATM": ("ATM", "Cash"),
    "SALARY": ("Salary", "Income"),
    "INTEREST": ("Interest", "Income"),
    "ZEPTO": ("Zepto", "Groceries"),
    "BLINKIT": ("Blinkit", "Groceries"),
    "DMART": ("DMart", "Groceries"),
    "FLIPKART": ("Flipkart", "Shopping"),
    "AJIO": ("Ajio", "Shopping"),
    "RAPIDO": ("Rapido", "Transport"),
    "MAKEMYTRIP": ("MakeMyTrip", "Travel"),
    "JIO": ("Jio", "Bills"),
    "SPOTIFY": ("Spotify", "Entertainment"),
    "HOTSTAR": ("Hotstar", "Entertainment"),
    "DOMINOS": ("Domino's", "Food"),
    "STARBUCKS": ("Starbucks", "Food"),
    "EMI": ("Loan EMI", "Loans"),
    "CHARGES": ("Bank charges", "Bills"),
    "NWD": ("ATM", "Cash"),
}

# words that tell us the kind of shop, for shops we don't know by name (matched as whole words)
CATEGORY_WORDS = {
    "Groceries": ["WAL-MART", "WALMART", "WINCO", "KROGER", "COSTCO", "ALDI", "SAFEWAY", "PUBLIX", "H-E-B", "HEB",
                  "TRADER JOE", "WHOLE FOODS", "SPROUTS", "TESCO", "SAINSBURY", "GROCERY", "SUPERMARKET", "MART"],
    "Food": ["RESTAURANT", "ROADHOUSE", "GRILL", "CAFE", "COFFEE", "PIZZA", "BURGER", "KITCHEN", "DINER", "BAR",
             "STARBUCKS", "MCDONALD", "CHIPOTLE", "TACO", "SUBWAY", "WENDY", "CHICK-FIL-A", "DOORDASH", "GRUBHUB",
             "OLIVE GARDEN", "NAMASTE", "BIRYANI", "7-ELEVEN", "DUNKIN", "PANERA", "BAKERY"],
    "Transport": ["UBER", "LYFT", "PARKING", "RACETRAC", "SHELL", "EXXON", "CHEVRON", "QT", "QUIKTRIP", "VALERO",
                  "MOBIL", "BP", "GAS", "FUEL", "TRANSIT", "METRO", "TOLL"],
    "Entertainment": ["CINEMARK", "AMC", "CINEMA", "THEATRE", "THEATER", "SPOTIFY", "NETFLIX", "HULU", "STEAM",
                      "PLAYSTATION", "XBOX"],
    "Shopping": ["TARGET", "AMAZON", "AMZN", "BEST BUY", "IKEA", "EBAY", "MACY", "NIKE", "APPLE.COM", "APPLE"],
    "Bills": ["VERIZON", "AT&T", "T-MOBILE", "COMCAST", "XFINITY", "SPECTRUM", "ELECTRIC", "UTILITY", "INSURANCE",
              "GEICO", "PROGRESSIVE", "FEE", "CHARGE"],
    "Health": ["CVS", "WALGREENS", "PHARMACY", "CLINIC", "HOSPITAL", "DENTAL", "MEDICAL"],
    "Income": ["PAYROLL", "DIRECT DEP", "SALARY", "INTEREST PAYMENT", "BONUS"],
}
PEOPLE_APPS = ("ZELLE", "VENMO", "CASH APP", "PAYPAL", "ONLINE TRANSFER", "WIRE TRANSFER", "INTERAC")
CARD_WORDS = r"(?:(?:RECURRING\s+)?(?:DEBIT\s+)?CARD\s+PURCHASE(?:\s+WITH\s+PIN)?|POS\s+PURCHASE|POS\s+DEBIT|PURCHASE\s+AUTHORIZED\s+ON)"


def words_of(description):
    return re.sub(r"[/\-.@_*:]", " ", description.upper()).split()


def card_purchase(description):
    """For card payments like 'Card Purchase 01/14 Texas Roadhouse #123 Denton TX Card 1234',
    returns (shop name, 'Denton, TX') or None."""
    m = re.search(CARD_WORDS + r"\s+(?:\d{1,2}/\d{1,2}\s+)?(.*)", description, re.I)
    if not m:
        return None
    rest = re.sub(r"^(TST|SQ|SP|PY|DD|PAYPAL)\s?\*\s?", "", m.group(1).strip(), flags=re.I)
    rest = re.sub(r"\s+Card\s*\d*\s*$", "", rest, flags=re.I)
    place = re.search(r"\s([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?)\s+([A-Z]{2})$", rest)
    name_part = rest[:place.start()] if place else rest
    words = []
    for word in name_part.split():
        if words and re.search(r"[#\d*]", word):
            break
        words.append(re.sub(r"\d+$", "", word.strip("*")) or word)
    shop = " ".join(words[:3]).strip() or "Card purchase"
    return shop.title() if shop.isupper() else shop, (f"{place.group(1)}, {place.group(2)}" if place else "")


def categorize(description):
    words = words_of(description)
    upper = description.upper()
    for keyword, value in MERCHANTS.items():
        if keyword in words:
            return value
    if {"UPI", "NEFT", "IMPS", "RTGS"} & set(words) or any(app in upper for app in PEOPLE_APPS):
        return ("Transfer to a person", "Transfers")  # we don't keep their name here
    card = card_purchase(description)
    shop = card[0] if card else "Other"
    for category, keys in CATEGORY_WORDS.items():
        if any(re.search(r"(?<![\w-])" + re.escape(k) + r"(?![A-Za-z-])", upper) for k in keys):
            return (shop if card else category, category)
    return (shop, "Other")


NOT_NAMES = {"RENT", "DR", "CR", "UPI", "NEFT", "IMPS", "RTGS", "TO", "BY", "TRANSFER", "PAYMENT", "SENT",
             "RECEIVED", "P2A", "P2M", "PAY", "INB", "MOB", "IB", "FROM", "REF", "NA", "OK"}


def other_person(description):
    """For a payment to or from a person, their name as written on your statement, e.g. 'Priya Sharma'.
    It's shown only to you in the table, and never sent to the AI."""
    app = re.search(r"\b(?:ZELLE|VENMO|CASH APP|PAYPAL|INTERAC)\b.*?\b(?:FROM|TO)\s+([A-Za-z][A-Za-z .'-]*?)(?=\s+\S*\d|\s*$)",
                    description, re.I)
    if app:
        return app.group(1).strip().title()
    m = re.search(r"\b(UPI|NEFT|IMPS|RTGS)\b", description.upper())
    if not m:
        return ""
    for part in re.split(r"[/\-]", description[m.start():]):
        part = part.strip()
        if (re.fullmatch(r"[A-Za-z][A-Za-z .]+", part) and len(part) > 2
                and not set(part.upper().split()) & NOT_NAMES and part.upper() not in MERCHANTS
                and part.upper() not in IFSC_BANKS):
            return part.title()
    return ""


BANKS = {  # name on the statement -> short name
    "JPMORGAN CHASE": "Chase", "CHASE": "Chase", "BANK OF AMERICA": "Bank of America", "WELLS FARGO": "Wells Fargo",
    "CITIBANK": "Citibank", "CAPITAL ONE": "Capital One", "U.S. BANK": "U.S. Bank", "PNC BANK": "PNC Bank",
    "TRUIST": "Truist", "TD BANK": "TD Bank", "DISCOVER BANK": "Discover", "ALLY BANK": "Ally Bank",
    "AMERICAN EXPRESS": "American Express", "NAVY FEDERAL": "Navy Federal", "CHIME": "Chime", "SCHWAB": "Charles Schwab",
    "BARCLAYS": "Barclays", "HSBC": "HSBC", "LLOYDS": "Lloyds", "NATWEST": "NatWest", "SANTANDER": "Santander",
    "ROYAL BANK OF CANADA": "RBC", "SCOTIABANK": "Scotiabank", "DEUTSCHE BANK": "Deutsche Bank",
    "STATE BANK OF INDIA": "SBI", "SBI": "SBI", "HDFC BANK": "HDFC Bank", "ICICI BANK": "ICICI Bank",
    "AXIS BANK": "Axis Bank", "KOTAK MAHINDRA": "Kotak Mahindra Bank", "PUNJAB NATIONAL BANK": "PNB",
    "BANK OF BARODA": "Bank of Baroda", "CANARA BANK": "Canara Bank", "UNION BANK": "Union Bank of India",
    "YES BANK": "Yes Bank", "INDUSIND": "IndusInd Bank", "IDFC FIRST": "IDFC First Bank",
}
IFSC_BANKS = {"SBIN": "SBI", "HDFC": "HDFC Bank", "ICIC": "ICICI Bank", "UTIB": "Axis Bank",
              "KKBK": "Kotak Mahindra Bank", "PUNB": "PNB", "BARB": "Bank of Baroda", "CNRB": "Canara Bank",
              "UBIN": "Union Bank of India", "YESB": "Yes Bank", "INDB": "IndusInd Bank", "IDFB": "IDFC First Bank"}


def find_bank(header):
    """Which bank the statement is from, using the bank's name or the IFSC code in the header."""
    saved = re.search(r"^Bank: (.+)$", header, re.M)  # our own tidy copy of an uploaded statement
    if saved:
        return saved.group(1).strip()
    upper = header.upper()
    for name, short in BANKS.items():
        if re.search(r"\b" + name + r"\b", upper):
            return short
    ifsc = re.search(r"IFSC\W*([A-Z]{4})0", upper)
    if ifsc and ifsc.group(1) in IFSC_BANKS:
        return IFSC_BANKS[ifsc.group(1)]
    line = re.search(r"^\s*([A-Z][A-Za-z ]*BANK(?: LTD| LIMITED)?)\b", header, re.M | re.I)
    return line.group(1).strip().title() if line else ""


US_BANKS = {"Chase", "Bank of America", "Wells Fargo", "Citibank", "Capital One", "U.S. Bank", "PNC Bank", "Truist",
            "TD Bank", "Discover", "Ally Bank", "American Express", "Navy Federal", "Chime", "Charles Schwab"}
UK_BANKS = {"Barclays", "Lloyds", "NatWest", "Santander"}


def find_currency(text, bank=""):
    """The statement's currency, from what's written on it or from the bank's country. '' if unsure."""
    saved = re.search(r"^Currency: ([A-Z]{3})$", text, re.M)  # our own tidy copy
    if saved:
        return saved.group(1)
    for code, signs in {"INR": r"₹|\bINR\b|\bRs\.?\s?\d", "GBP": r"£|\bGBP\b", "EUR": r"€|\bEUR\b",
                        "CAD": r"C\$|\bCAD\b", "AUD": r"A\$|\bAUD\b", "SGD": r"S\$|\bSGD\b", "AED": r"\bAED\b",
                        "USD": r"\$|\bUSD\b"}.items():
        if re.search(signs, text):
            return code
    if bank in US_BANKS:
        return "USD"
    if bank in UK_BANKS:
        return "GBP"
    if bank in set(BANKS.values()) | set(IFSC_BANKS.values()):
        return "INR"
    return ""


def bank_of_statement(path):
    _, header = reader.read_statement(path, path)
    return find_bank(header)


def currency_of_statement(path):
    _, header = reader.read_statement(path, path)
    return find_currency(header, find_bank(header))


def find_name(text):
    """Find the account holder's name in the header text, e.g. 'Account Holder: Asha Verma' or 'Dear Asha Verma,'.
    We only keep it so privacy.py can make sure it never leaks."""
    m = (re.search(r"(?:(?i:account holder|account name|customer name|customer|name)\s*:|Dear)\s*"
                   r"(?:(?i:mr|mrs|ms|miss|shri|smt|dr)\.?\s+)?([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)+)", text)
         or re.search(r"^\s*(?i:mr|mrs|ms|miss|shri|smt)\.?\s+([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)+)\s*$", text, re.M))
    return m.group(1) if m else ""


def payment_mode(description, location):
    """Online or in person. A shop location on the statement, an ATM or cash means in person."""
    text = description.upper()
    if location or "ATM" in text or text.startswith("CASH"):
        return "In person"
    return "Online"


def transaction_id(date, description, amount):
    """The bank's reference number if the description has one, otherwise a short made-up ID."""
    # only the reference right after UPI/NEFT/IMPS, so account or phone numbers are never used
    ref = re.match(r"(UPI|NEFT|IMPS|RTGS)/(DR|CR)/([A-Z]?\d{10,})/", description)
    if ref:
        return ref.group(3)
    return "TXN" + hashlib.sha1(f"{date}{description}{amount}".encode()).hexdigest()[:8].upper()


MAPS = "https://www.google.com/maps/search/?api=1&query="
COORDS = re.compile(r"\s*\((-?\d{1,2}\.\d+),\s*(-?\d{1,3}\.\d+)\)\s*$")  # "(12.9716, 77.6412)" at the end


def where(t, city=""):
    """(text to show, Google Maps link or None) for where a payment was made.
    Only in-person payments at shops or ATMs get a map. Payments to people never do,
    so nobody's home address is ever shown (we show who it was instead)."""
    if t.get("manual") and not t["location"]:
        return "Not given", None
    if t.get("spent_by_hand"):
        return f"{t['location'] or 'ATM'} ({t['spent_by_hand']:,.2f} of this was spent by hand)", None
    if t.get("person") and t["category"] in ("Transfers", "Rent"):
        return ("Received from " if t["type"] == "credit" else "Sent to ") + t["person"], None
    if t["category"] == "Transfers":
        return "Person-to-person", None
    if t["type"] == "credit":
        return "Money received", None
    if t["mode"] == "Online":
        return "Online payment", None
    # exact pin when the statement gives the shop's coordinates, otherwise search for the address
    pin = COORDS.search(t["location"])
    if pin:
        return COORDS.sub("", t["location"]), MAPS + f"{pin.group(1)},{pin.group(2)}"
    place = t["location"] or f"{t['merchant']} {city}".strip()
    return place, MAPS + urllib.parse.quote(place)


def load_statement(path):
    """Returns (transactions, account_holder_name). Works with .csv and .pdf files.

    The header (name, account number, address) is only used to find the name,
    and is then thrown away.
    """
    rows, header = reader.read_statement(path, path)

    transactions = []
    for row in rows:
        description = row.get("Description", "")
        location = row.get("Location", "") or ""
        card = card_purchase(description)
        online = re.search(r"\bWEB\b|\.COM|RECURRING|ONLINE", description, re.I)
        if not location and card and card[1] and not online:
            location = f"{card[0]}, {card[1]}"  # shop name + city, for the map
        debit = float(row.get("Debit") or 0)
        credit = float(row.get("Credit") or 0)
        day, month, year = row["Date"].split("/")
        merchant, category = categorize(description)
        transactions.append({
            "date": f"{year}-{month}-{day}",
            "month": f"{year}-{month}",
            "merchant": merchant,
            "category": category,
            "amount": debit or credit,
            "type": "debit" if debit else "credit",
            "mode": payment_mode(description, location),
            "id": transaction_id(row["Date"], description, row.get("Debit") or row.get("Credit")),
            "location": "" if category == "Transfers" else location,
            "person": other_person(description) if category in ("Transfers", "Rent") else "",
            "raw": description,  # only used locally, never sent
        })
    return transactions, find_name(header)


CASH_CATEGORIES = ["Food", "Groceries", "Transport", "Shopping", "Bills", "Health", "Entertainment", "Travel",
                   "Rent", "Other"]


def cash_in_currency(entries, to_currency, get_rate):
    """Converts each cash entry to the statement's currency (an entry can be in USD while the
    statement is in INR). get_rate(from, to) -> (rate, is_live), like currency.get_rate."""
    out = []
    for e in entries:
        cur = e.get("currency") or to_currency
        rate = 1.0 if cur == to_currency else get_rate(cur, to_currency)[0]
        out.append(dict(e, amount=round(e["amount"] * rate, 2), original=(e["amount"], cur)))
    return out


def add_cash_spending(txns, entries, for_ai=False):
    """Adds the cash you spent by hand to the statement's transactions.

    Cash taken out at an ATM is already 'money out' on the statement (category Cash). So cash you spent
    from it is first taken off that month's withdrawals, and only what's left over counts as extra money
    out. Example: you took out 5,000 and spent 1,200 on food -> Food 1,200 + Cash 3,800 = still 5,000 out.
    for_ai=True leaves out what you typed (only category and amount), for the chat bot."""
    import copy
    out = copy.deepcopy(txns)
    for e in entries:
        month = e["date"][:7]
        left = e["amount"]
        # take it off this month's ATM withdrawals first (newest first)
        for t in sorted((t for t in out if t["month"] == month and t["category"] == "Cash" and t["type"] == "debit"
                         and t["amount"] > 0), key=lambda t: t["date"], reverse=True):
            used = min(left, t["amount"])
            t["amount"] = round(t["amount"] - used, 2)
            t["spent_by_hand"] = round(t.get("spent_by_hand", 0) + used, 2)
            left -= used
            if left <= 0:
                break
        out.append({
            "date": e["date"], "month": month, "type": "debit", "amount": e["amount"],
            "merchant": f"Cash: {e['category']}" if for_ai else e["spent_on"],
            "category": e["category"], "mode": f"{e.get('paid_with', 'Cash')} (added by you)",
            "id": e["id"], "location": "" if for_ai else e.get("location", ""), "person": "", "raw": "",
            "manual": True,
        })
    return sorted(out, key=lambda t: t["date"])


def money(x):
    return f"{x:,.2f}"  # 1,750.00 (the comma also keeps it from looking like an account number)


def spending_by_category(txns, month=None):
    totals = defaultdict(float)
    for t in txns:
        if t["type"] == "debit" and (month is None or t["month"] == month):
            totals[t["category"]] += t["amount"]
    lines = [f"{cat}: {money(v)}" for cat, v in sorted(totals.items(), key=lambda x: -x[1])]
    return f"Total spent: {money(sum(totals.values()))}\n" + "\n".join(lines)


def top_merchants(txns, n=5, month=None):
    totals = defaultdict(float)
    for t in txns:
        if t["type"] == "debit" and (month is None or t["month"] == month):
            totals[t["merchant"]] += t["amount"]
    top = sorted(totals.items(), key=lambda x: -x[1])[:n]
    return "\n".join(f"{m}: {money(v)}" for m, v in top)


def income_and_expenses(txns, month=None):
    picked = [t for t in txns if month is None or t["month"] == month]
    income = sum(t["amount"] for t in picked if t["type"] == "credit")
    spent = sum(t["amount"] for t in picked if t["type"] == "debit")
    rate = round((income - spent) / income * 100) if income else 0
    return f"Income: {money(income)}\nExpenses: {money(spent)}\nSaved: {money(income - spent)} ({rate}%)"


def list_transactions(txns, category, month=None):
    rows = [t for t in txns
            if t["category"].lower() == category.lower() and (month is None or t["month"] == month)]
    # note: no raw description here, just the safe fields
    return "\n".join(f"{t['date']}  {t['merchant']}  {money(t['amount'])}  {t['type']}" for t in rows) or "Nothing found."


WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]


def filter_period(txns, mode, value):
    """Pick the transactions for the period chosen on the dashboard.
    mode: "Date" (value = a date), "Weekday" (value = (weekday, month name, year), e.g. every Wednesday
          in May 2024), "Month" (value = (month name, year)), "Year" (value = year as text),
          "Date range" (value = (start date, end date)), "Up to a date" (value = a date),
          "Day" (value = weekday name, every week of the statement)."""
    from datetime import date as _date
    out = []
    for t in txns:
        d = _date.fromisoformat(t["date"])
        if (mode == "Date" and d == value) or \
           (mode == "Weekday" and (WEEKDAYS[d.weekday()], MONTH_NAMES[d.month - 1], d.year) == tuple(value)) or \
           (mode == "Day" and WEEKDAYS[d.weekday()] == value) or \
           (mode == "Month" and (MONTH_NAMES[d.month - 1], d.year) == tuple(value)) or \
           (mode == "Year" and str(d.year) == str(value)) or \
           (mode == "Date range" and value[0] <= d <= value[-1]) or \
           (mode == "Up to a date" and d <= value) or mode == "All":
            out.append(t)
    return out

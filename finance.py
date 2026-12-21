# finance.py
# Reads the bank statement (CSV or PDF) and does all the maths locally.
# The LLM never sees the raw file, only the small results from these functions.

import csv
import hashlib
import re
import urllib.parse
from collections import defaultdict

import pdfplumber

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
}


def categorize(description):
    words = description.upper().replace("/", " ").replace(".", " ").split()
    for keyword, value in MERCHANTS.items():
        if keyword in words:
            return value
    if description.startswith(("UPI", "NEFT", "IMPS")):
        return ("Transfer to a person", "Transfers")  # we don't keep their name
    return ("Other", "Other")


NOT_NAMES = {"RENT", "DR", "CR", "UPI", "NEFT", "IMPS", "RTGS"}


def other_person(description):
    """For a payment to or from a person, their name as written on your statement, e.g. 'Priya Sharma'.
    It's shown only to you in the table, and never sent to the AI."""
    if not description.startswith(("UPI", "NEFT", "IMPS", "RTGS")):
        return ""
    for part in description.split("/")[3:]:
        if re.fullmatch(r"[A-Za-z][A-Za-z .]+", part) and part.upper() not in NOT_NAMES:
            return part.title()
    return ""


BANKS = {  # name on the statement -> short name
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
    upper = header.upper()
    for name, short in BANKS.items():
        if re.search(r"\b" + name + r"\b", upper):
            return short
    ifsc = re.search(r"IFSC\W*([A-Z]{4})0", upper)
    if ifsc and ifsc.group(1) in IFSC_BANKS:
        return IFSC_BANKS[ifsc.group(1)]
    line = re.search(r"^\s*([A-Z][A-Za-z ]*BANK(?: LTD| LIMITED)?)\b", header, re.M | re.I)
    return line.group(1).strip().title() if line else ""


def bank_of_statement(path):
    _, header = read_pdf(path) if path.lower().endswith(".pdf") else read_csv(path)
    return find_bank(header)


def find_name(text):
    """Find the account holder's name in the header text, e.g. 'Account Holder: Asha Verma' or 'Dear Asha Verma,'.
    We only keep it so privacy.py can make sure it never leaks."""
    m = re.search(r"(?:Account Holder|Customer Name|Name|Dear)\s*:?\s*([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)+)", text)
    return m.group(1) if m else ""


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Date,"))
    return list(csv.DictReader(lines[start:])), "\n".join(lines[:start])


def read_pdf(path):
    """Reads the transaction table from a PDF, locally. The PDF text is never sent anywhere."""
    rows, header, columns = [], "", None
    with pdfplumber.open(path) as pdf:
        header = (pdf.pages[0].extract_text() or "").split("\nDate ")[0]  # only the top part, not the table
        for page in pdf.pages:
            for table in page.extract_tables():
                for row in table:
                    cells = [(cell or "").replace("\n", " ").strip() for cell in row]
                    if cells and cells[0] == "Date":
                        columns = cells  # the table's header row, e.g. Date, Description, Debit...
                    # keep only real transaction rows (they start with a date like 01/10/2026)
                    elif columns and re.match(r"\d{2}/\d{2}/\d{4}$", cells[0]):
                        rows.append(dict(zip(columns, cells)))
    return rows, header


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
    rows, header = read_pdf(path) if path.lower().endswith(".pdf") else read_csv(path)

    transactions = []
    for row in rows:
        description = row.get("Description", "")
        location = row.get("Location", "") or ""
        debit = float((row.get("Debit") or "").replace(",", "") or 0)
        credit = float((row.get("Credit") or "").replace(",", "") or 0)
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
            "id": transaction_id(row["Date"], description, debit or credit),
            "location": "" if category == "Transfers" else location,
            "person": other_person(description) if category in ("Transfers", "Rent") else "",
            "raw": description,  # only used locally, never sent
        })
    return transactions, find_name(header)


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
    mode: "Day" (value = weekday name), "Month" (value = (month name, year)),
          "Year" (value = year as text), "Up to a date" (value = a date)."""
    from datetime import date as _date
    out = []
    for t in txns:
        d = _date.fromisoformat(t["date"])
        if (mode == "Day" and WEEKDAYS[d.weekday()] == value) or \
           (mode == "Month" and (MONTH_NAMES[d.month - 1], d.year) == value) or \
           (mode == "Year" and str(d.year) == value) or \
           (mode == "Up to a date" and d <= value) or mode == "All":
            out.append(t)
    return out

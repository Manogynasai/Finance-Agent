# finance.py
# Reads the bank statement (CSV or PDF) and does all the maths locally.
# The LLM never sees the raw file, only the small results from these functions.

import csv
import re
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


def find_name(text):
    """Find the account holder's name in the header text, e.g. 'Account Holder: Asha Verma' or 'Dear Asha Verma,'.
    We only keep it so privacy.py can make sure it never leaks."""
    m = re.search(r"(?:Account Holder|Customer Name|Name|Dear)\s*:?\s*([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)+)", text)
    return m.group(1) if m else ""


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Date,"))
    rows = [[r["Date"], r["Description"], r["Debit"], r["Credit"]] for r in csv.DictReader(lines[start:])]
    return rows, "\n".join(lines[:start])


def read_pdf(path):
    """Reads the transaction table from a PDF, locally. The PDF text is never sent anywhere."""
    rows, header = [], ""
    with pdfplumber.open(path) as pdf:
        header = pdf.pages[0].extract_text() or ""
        for page in pdf.pages:
            for table in page.extract_tables():
                for row in table:
                    # keep only real transaction rows (they start with a date like 01/10/2026)
                    if row and re.match(r"\d{2}/\d{2}/\d{4}$", (row[0] or "").strip()):
                        rows.append([(cell or "").replace("\n", " ").strip() for cell in row[:4]])
    return rows, header


def load_statement(path):
    """Returns (transactions, account_holder_name). Works with .csv and .pdf files.

    The header (name, account number, address) is only used to find the name,
    and is then thrown away.
    """
    rows, header = read_pdf(path) if path.lower().endswith(".pdf") else read_csv(path)

    transactions = []
    for date, description, debit, credit in rows:
        debit = float(debit.replace(",", "") or 0)
        credit = float(credit.replace(",", "") or 0)
        day, month, year = date.split("/")
        merchant, category = categorize(description)
        transactions.append({
            "date": f"{year}-{month}-{day}",
            "month": f"{year}-{month}",
            "merchant": merchant,
            "category": category,
            "amount": debit or credit,
            "type": "debit" if debit else "credit",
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

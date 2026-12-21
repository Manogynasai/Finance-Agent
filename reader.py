# reader.py
# Reads bank statements (PDF or CSV) from banks in any country into one simple format:
#   Date (dd/mm/yyyy), Description, Debit, Credit, Location
# Banks name their columns differently (Txn Date, Narration, Withdrawal Amt, Posted Date, Payee...),
# so we look for any of the usual names. If the PDF has no table we can find, we read it line by line.
# Dates can be day-first (India, UK: 25/10/2026) or month-first (US: 10/25/2026, or just 10/25),
# so we look at the whole statement first to work out which one it uses.
# Everything here runs locally. Nothing from the statement is sent anywhere.

import csv
import datetime
import io
import re

import pdfplumber


class StatementError(Exception):
    """A problem with the file, with a message that's OK to show the user."""


class NeedsPassword(StatementError):
    pass


# the names banks use for each column (lowercase, without brackets or dots), most specific first
COLUMN_NAMES = {
    "date": ["txn date", "transaction date", "tran date", "trans date", "date", "posting date", "posted date",
             "post date", "booking date", "value date", "value dt", "txn dt"],
    "description": ["description", "narration", "particulars", "transaction details", "transaction remarks",
                    "remarks", "details", "transaction description", "transaction particulars", "payee",
                    "merchant", "memo", "reference", "name"],
    "debit": ["debit", "debit amount", "debits", "withdrawal", "withdrawals", "withdrawal amt", "withdrawal amount",
              "withdrawals and debits", "withdrawals & debits", "dr amount", "dr", "paid out", "money out",
              "amount debited", "charges", "payments"],
    "credit": ["credit", "credit amount", "credits", "deposit", "deposits", "deposit amt", "deposit amount",
               "deposits and credits", "deposits & credits", "deposits and additions", "cr amount", "cr",
               "paid in", "money in", "amount credited"],
    "amount": ["amount", "transaction amount", "txn amount", "amt"],
    "drcr": ["dr/cr", "cr/dr", "dr / cr", "debit/credit", "type", "txn type", "transaction type"],
    "location": ["location"],
}

DATE_AT_START = re.compile(
    r"^\s*(\d{1,2}[/\-. ](?:\d{1,2}|[A-Za-z]{3,9})[/\-. ,]+\d{2,4}(?!\d)|\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|[A-Za-z]{3,9}\.? \d{1,2},? \d{4}|\d{1,2}/\d{1,2}(?![/\d]))")
DATE_FORMATS = ["%d/%m/%Y", "%d/%m/%y", "%d/%b/%Y", "%d/%b/%y", "%d/%B/%Y", "%d/%B/%y", "%Y/%m/%d",
                "%b/%d/%Y", "%B/%d/%Y"]
AMOUNT = re.compile(r"(?<![\w.,/])\(?[-−]?\s?(?:₹|Rs\.?|INR|\$|€|£)?\s?[-−]?\d[\d,.]*[.,]\d{2}(?![\d/])\)?"
                    r"(?:-|\s?(?:Cr|Dr|CR|DR)\b)?")
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]

# how this statement writes dates. Set by read_statement() for each file.
STYLE = {"month_first": False, "year": datetime.date.today().year, "end_month": 12}


def detect_style(text):
    """Works out if dates are month-first (US) or day-first, and the statement's year
    (needed when dates are written without a year, like 01/15)."""
    day_first = month_first = 0
    for a, b in re.findall(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](?:\d{4}|\d{2})\b", text):
        day_first += int(a) > 12
        month_first += int(b) > 12
    if day_first == month_first:  # can't tell from the dates: US dollar statements are month-first
        month_first = int(bool(re.search(r"\$\s?\d", text)) and not re.search(r"₹|\bINR\b|\bRs\.", text))
        day_first = 0
    year, end_month = datetime.date.today().year, 12
    written = re.findall(r"\b(" + "|".join(MONTHS) + r")\s+\d{1,2},?\s*(\d{4})", text, re.I)
    if written:
        last = max(written, key=lambda m: (int(m[1]), MONTHS.index(m[0].lower())))
        year, end_month = int(last[1]), MONTHS.index(last[0].lower()) + 1
    elif years := re.findall(r"\b(20\d\d)\b", text):
        year = max(int(y) for y in years)
    return {"month_first": month_first > day_first, "year": year, "end_month": end_month}
CREDIT_WORDS = ("SALARY", "REFUND", "INTEREST", "DEPOSIT", "REVERSAL", "CASHBACK", "/CR/", " CR ", "BY TRANSFER")


def clean_name(cell):
    """'Withdrawal Amt.(INR)' -> 'withdrawal amt'"""
    text = re.sub(r"\(.*?\)", " ", (cell or "").lower())
    text = text.replace(".", " ").replace("₹", " ").replace("\n", " ")
    return " ".join(text.split())


def find_columns(cells):
    """If this row is the table's header row, returns {field: column number}. Otherwise None."""
    names = [clean_name(c) for c in cells]
    found = {}
    for field, options in COLUMN_NAMES.items():
        for option in options:
            matches = [i for i, n in enumerate(names) if n == option and i not in found.values()]
            if matches:
                found[field] = matches[0]
                break
    has_money = "debit" in found or "credit" in found or "amount" in found
    return found if "date" in found and "description" in found and has_money else None


def parse_date(text):
    """Lots of date styles -> 'dd/mm/yyyy', or None if it isn't a date."""
    m = DATE_AT_START.match(text or "")
    if not m:
        return None
    value = re.sub(r"[\-. ,]+", "/", m.group(1).strip())
    parts = value.split("/")
    if all(p.isdigit() for p in parts) and len(parts[0]) <= 2:
        if len(parts) == 2:  # no year, like 01/15: US style month/day, year from the statement period
            month, day = (int(parts[0]), int(parts[1])) if STYLE["month_first"] else (int(parts[1]), int(parts[0]))
            year = STYLE["year"] - (month > STYLE["end_month"])
            parts = [str(day), str(month), str(year)]
        elif STYLE["month_first"]:
            parts = [parts[1], parts[0], parts[2]]
        value = "/".join(parts)
    for fmt in DATE_FORMATS:
        try:
            return datetime.datetime.strptime(value, fmt).strftime("%d/%m/%Y")
        except ValueError:
            pass
    return None


def parse_amount(text):
    """'1,234.50 Cr' -> (1234.5, 'cr'). '(500.00)', '-$500.00' or '500.00-' -> (-500.0, None).
    '1.234,50' (Europe) -> 1234.5. Blank -> (None, None)."""
    text = (text or "").strip().replace("−", "-")
    hint = "cr" if re.search(r"\bcr\b", text, re.I) else "dr" if re.search(r"\bdr\b", text, re.I) else None
    negative = bool(re.search(r"^\(|^-|-\s?[$€£₹]?\s?\d|\d-$", text))
    number = re.sub(r"[^\d.,]", "", text)
    if re.search(r",\d{2}$", number):  # comma is the decimal point
        number = number.replace(".", "").replace(",", ".")
    number = number.replace(",", "")
    if not number or number == ".":
        return None, hint
    try:
        value = float(number)
    except ValueError:
        return None, hint
    return (-value if negative else value), hint


def make_row(date, description, amount, is_credit, location=""):
    amount = f"{abs(amount):.2f}"
    return {"Date": date, "Description": " ".join(description.split()), "Location": location,
            "Debit": "" if is_credit else amount, "Credit": amount if is_credit else ""}


def rows_from_table(table, columns=None):
    """Turns table rows (lists of cells) into our rows. Also handles descriptions that wrap onto the next line."""
    rows = []
    for raw in table:
        cells = [(c or "").replace("\n", " ").strip() for c in raw]
        header = find_columns(cells)
        if header:
            columns = header
            continue
        if not columns or len(cells) <= max(columns.values()):
            continue

        def cell(field):
            return cells[columns[field]] if field in columns else ""

        date = parse_date(cell("date"))
        if not date:
            # no date: probably the rest of the previous row's description
            if rows and cell("description") and not any(parse_amount(cell(f))[0] for f in ("debit", "credit", "amount")):
                rows[-1]["Description"] += " " + cell("description")
            continue
        debit, _ = parse_amount(cell("debit"))
        credit, _ = parse_amount(cell("credit"))
        if debit or credit:
            row = make_row(date, cell("description"), credit or debit, bool(credit) and not debit, cell("location"))
        else:
            amount, hint = parse_amount(cell("amount"))
            if not amount:
                continue
            kind = cell("drcr").lower()
            is_credit = (kind.startswith("c") or hint == "cr") if (kind or hint) else amount > 0
            row = make_row(date, cell("description"), amount, is_credit, cell("location"))
        rows.append(row)
    return rows, columns


def rows_from_text(lines):
    """For PDFs without a readable table: each transaction line starts with a date and ends with
    the amount and the balance. Whether it's money in or out comes from how the balance changed."""
    rows, balance = [], None
    has_negatives = any((parse_amount(a)[0] or 0) < 0 for line in lines if parse_date(line) for a in AMOUNT.findall(line)[-2:-1])
    for line in lines:
        if balance is None and re.search(r"(opening|beginning|previous|starting) balance", line, re.I):
            amounts = AMOUNT.findall(line)
            balance = parse_amount(amounts[-1])[0] if amounts else None
        date = parse_date(line)
        if not date:
            if rows and re.search(r"[A-Za-z]{2}", line) and not AMOUNT.search(line) and len(line) < 60:
                rows[-1]["Description"] += " " + line.strip()  # description that wrapped onto the next line
            continue
        rest = DATE_AT_START.sub("", line, count=1)
        rest = DATE_AT_START.sub("", rest, count=1)  # a second date (value date), if there is one
        amounts = list(AMOUNT.finditer(rest))
        if not amounts:
            continue
        description = rest[:amounts[0].start()].strip(" -|")
        values = [parse_amount(a.group()) for a in amounts]
        if len(values) >= 2:
            (amount, hint), (new_balance, _) = values[-2], values[-1]
        else:
            (amount, hint), new_balance = values[-1], None
        if amount is None:
            continue
        if amount < 0:
            is_credit = False
        elif balance is not None and new_balance is not None:
            is_credit = new_balance > balance
        elif hint:
            is_credit = hint == "cr"
        else:
            is_credit = any(w in f" {description.upper()} " for w in CREDIT_WORDS) or has_negatives
        if new_balance is not None:
            balance = new_balance
        rows.append(make_row(date, description, amount, is_credit))
    return rows


def header_lines(lines):
    """The top of the statement (bank name, account holder...), up to where the transactions start."""
    top = []
    for line in lines:
        if (parse_date(line) and AMOUNT.search(line)) or re.match(r"\s*(txn |tran |transaction |value |posting )?date\b", line, re.I):
            break
        top.append(line)
    return "\n".join(top[:40])


def possible_header(cells, following):
    """For the AI helper: a row that looks like column names (short words, no numbers),
    followed by rows that start with dates. Only these names would ever be sent."""
    names = [c for c in cells if c]
    return (len(names) >= 3 and all(len(c) < 30 and not re.search(r"\d", c) for c in names)
            and any(parse_date(c) for row in following for c in row[:3] if c))


def rows_with_ai_help(tables, ask_columns):
    """Last try for a layout we don't know: ask the AI which column is which, sending ONLY the column names."""
    for table in tables:
        cells_list = [[(c or "").replace("\n", " ").strip() for c in row] for row in table]
        for i, cells in enumerate(cells_list):
            if not possible_header(cells, cells_list[i + 1:i + 4]):
                continue
            answer = ask_columns(cells) or {}
            columns = {field: cells.index(name) for field, name in answer.items()
                       if field in COLUMN_NAMES and name in cells}
            if "date" in columns and "description" in columns and ({"debit", "credit", "amount"} & set(columns)):
                rows, _ = rows_from_table(cells_list[i + 1:], columns)
                if rows:
                    return rows
    return []


def read_pdf(file, password=""):
    """Returns (rows, header text, tables). file can be a path or an open file."""
    try:
        pdf = pdfplumber.open(file, password=password or "")
    except Exception as e:
        if "password" in repr(e).lower() or "encrypt" in repr(e).lower():
            raise NeedsPassword("This PDF is locked with a password.")
        raise StatementError("This file doesn't look like a normal PDF. Try downloading the statement again.")
    with pdf:
        try:
            texts = [page.extract_text() or "" for page in pdf.pages]
        except Exception as e:
            if "password" in repr(e).lower() or "encrypt" in repr(e).lower():
                raise NeedsPassword("This PDF is locked with a password.")
            raise
        if not "".join(texts).strip():
            raise StatementError("This PDF has no text in it (it's probably a scanned image). "
                                 "Please download the statement from your online banking as a PDF instead.")
        STYLE.update(detect_style("\n".join(texts)))
        lines = "\n".join(texts).splitlines()
        rows, columns, tables = [], None, []
        for page in pdf.pages:
            for table in page.extract_tables():
                tables.append(table)
                found, columns = rows_from_table(table, columns)
                rows += found
        if not rows:
            rows = rows_from_text(lines)
    # balance lines (like 'Beginning Balance $1,000.00') show the currency, so keep them with the header
    balances = [line for line in lines if re.search(r"balance", line, re.I) and AMOUNT.search(line)][:4]
    return rows, "\n".join([header_lines(texts[0].splitlines() if texts else [])] + balances), tables


def read_csv(text):
    STYLE.update(detect_style(text))
    table = list(csv.reader(io.StringIO(text)))
    rows, _ = rows_from_table(table)
    start = next((i for i, cells in enumerate(table) if find_columns(cells)), 0)
    return rows, "\n".join(",".join(cells) for cells in table[:start]), [table]


def read_statement(file, filename, password="", ask_columns=None):
    """Returns (rows, header text) for a PDF or CSV, from a path or the uploaded bytes.
    ask_columns (optional) is the AI helper for layouts we don't know. It only gets column names."""
    if isinstance(file, (bytes, bytearray)):
        file = io.BytesIO(file)
    if filename.lower().endswith(".pdf"):
        rows, header, tables = read_pdf(file, password)
    else:
        data = open(file, "rb").read() if isinstance(file, str) else file.read()
        rows, header, tables = read_csv(data.decode("utf-8-sig", errors="replace"))
    if not rows and ask_columns:
        rows = rows_with_ai_help(tables, ask_columns)
    if not rows:
        raise StatementError("I couldn't find any transactions in this statement.")
    return rows, header


def to_simple_csv(rows, bank, holder, currency=""):
    """The tidy version we keep: just the bank, the name (only used to hide it from the AI) and
    the transactions. The account number, address and the rest of the header are thrown away."""
    out = io.StringIO()
    out.write(f"Bank: {bank}\nAccount Holder: {holder}\nCurrency: {currency}\n")
    writer = csv.DictWriter(out, fieldnames=["Date", "Description", "Debit", "Credit", "Location"])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()

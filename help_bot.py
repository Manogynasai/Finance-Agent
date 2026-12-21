# help_bot.py
# Built-in answers that work without any AI key:
#  - simple spending questions ("food in october?", "how much did I save?")
#  - questions about the app (privacy, files, accounts, errors) from a small FAQ
# The FAQ is also given to the AI, so it can answer the same how-to questions.

import finance

# (keywords, answer)
FAQ = [
    (["location", "map", "where was", "transaction id", "find a transaction", "online or in person"],
     "Every transaction gets a Transaction ID (the bank's reference number when there is one) and is marked "
     "Online or In person. For in-person payments at shops and ATMs, the Location column has a 'View on map' "
     "link to Google Maps. Use 'Find a transaction by ID' at the bottom of the dashboard to look one up. "
     "Payments to people show who you paid or who paid you, but never a location, to protect their privacy."),
    (["forgot", "reset password", "forgot password", "reset link", "lost password"],
     "Click 'Forgot password?' on the Login tab, enter your account's email and click 'Send reset link'. "
     "Open the link in the email, type your new password twice and click Save. The link works once, for 30 minutes."),
    (["format", "my bank", "not working", "couldn't read", "us bank", "chase", "any bank", "locked", "statement password"],
     "The app reads PDF or CSV statements from banks in any country: India, the US, the UK, Europe and more. "
     "It understands the usual column names (Date, Txn Date, Narration, Description, Withdrawals, Deposits, "
     "Amount...), US and Indian date styles, and works out the currency. If the PDF is locked, it asks for the "
     "password (never saved). Scanned photos of statements can't be read; download the PDF from online banking."),
    (["which bank", "bank name", "sbi", "hdfc", "icici"],
     "The app reads the top of your statement (the bank's name or IFSC code) and shows which bank it's from, "
     "like SBI, HDFC Bank or ICICI Bank. That's only shown to you."),
    (["usd", "inr", "currency", "rupee", "dollar", "euro", "convert"],
     "Amounts are in your bank statement's currency (INR for the sample, set yours in Settings). Use the "
     "Currency dropdown on the dashboard to see them in USD, EUR, GBP and more. Conversion uses live "
     "exchange rates when available, otherwise approximate ones."),
    (["safe", "private", "privacy", "secure", "share", "send", "sent", "account number", "personal"],
     "Your statement is read by this app itself and never sent to the AI. The AI only gets small results "
     "like 'Food: 1,750.00'. Your name, account number, IFSC, card numbers and UPI IDs are masked, and "
     "every result is checked before it's sent."),
    (["pdf", "csv", "file", "format", "upload", "bank", "support", "read my"],
     "Upload a PDF or CSV statement with the upload box at the top of the page. The app "
     "looks for a table with Date, Description, Debit and Credit columns. Every bank's PDF looks a bit "
     "different, so some statements may not be read yet."),
    (["store", "save my", "keep", "delete", "stored"],
     "Your statement is saved in a folder only your account can use. You can remove it any time with "
     "'Delete my statement' in the sidebar. Passwords are stored as salted hashes, never as plain text."),
    (["create account", "login", "log in", "sign up", "logout", "log out", "forgot", "password"],
     "Create an account with a username and a password of at least 8 characters, then log in. Each user "
     "only sees their own statement. There's no password reset yet."),
    (["key", "api", "groq", "gemini", "ollama", "llm", "model", "ai"],
     "The AI is set with LLM and an API key (e.g. GROQ_API_KEY) in .env, or in Streamlit's Secrets when "
     "deployed. Without a key the app still works with simple built-in answers."),
    (["category", "categories", "other", "merchant"],
     "Categories come from a keyword list in finance.py (e.g. SWIGGY is Food). Payments to people are "
     "'Transfers'. Anything not in the list is 'Other'."),
    (["how does", "how it works", "mcp", "tool", "langchain"],
     "The app has an MCP server with tools like 'spending by category'. The AI agent connects to it and "
     "decides which tool to call. The tool does the maths and returns a short answer."),
]
FAQ_TEXT = "\n".join("- " + answer for _, answer in FAQ)

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
CATEGORY_WORDS = {"food": "Food", "eat": "Food", "swiggy": "Food", "zomato": "Food", "grocer": "Groceries",
                  "shop": "Shopping", "rent": "Rent", "bill": "Bills", "electric": "Bills",
                  "transport": "Transport", "uber": "Transport", "cab": "Transport", "travel": "Travel",
                  "health": "Health", "medic": "Health", "entertain": "Entertainment", "movie": "Entertainment",
                  "netflix": "Entertainment", "cash": "Cash", "atm": "Cash", "transfer": "Transfers"}


def find_month(q, txns):
    for i, name in enumerate(MONTHS):
        if name in q:
            matches = sorted({t["month"] for t in txns if t["month"].endswith(f"-{i + 1:02d}")})
            if matches:
                return matches[-1]
    return None


def bullets(text):
    return "\n".join("- " + line for line in text.splitlines())


def pretty(month):
    """'2026-10' -> 'October 2026'"""
    year, m = month.split("-")
    names = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]
    return f"{names[int(m) - 1]} {year}"


def overview(txns):
    months = sorted({t["month"] for t in txns})
    lines = [f"- **{pretty(m)}**: " + finance.income_and_expenses(txns, m).replace("\n", ", ") for m in months]
    return f"Your statement has {len(txns)} transactions.\n\n" + "\n".join(lines)


def simple_answer(question, txns):
    """Answer without an AI, using keywords."""
    q = question.lower()
    month = find_month(q, txns)
    when = f" in {pretty(month)}" if month else ""

    if any(w in q for w in ("uploaded", "check", "overview", "summar", "each month", "per month", "monthly")) \
            or q.strip(" !.") in ("hi", "hello", "hey"):
        return overview(txns)
    category = next((c for word, c in CATEGORY_WORDS.items() if word in q), None)

    if category and any(w in q for w in ("list", "show", "transactions", "which")):
        return f"Your {category} transactions{when}:\n\n" + bullets(finance.list_transactions(txns, category, month))
    if category:
        rows = [t for t in txns if t["category"] == category and t["type"] == "debit"
                and (month is None or t["month"] == month)]
        return (f"You spent {finance.money(sum(t['amount'] for t in rows))} on {category}{when}, "
                f"across {len(rows)} transactions.")
    if any(w in q for w in ("save", "saving", "income", "earn", "salary", "total spent", "expenses")):
        return f"Your totals{when}:\n\n" + bullets(finance.income_and_expenses(txns, month))
    if any(w in q for w in ("top", "most", "biggest", "where")):
        return f"Where most of your money went{when}:\n\n" + bullets(finance.top_merchants(txns, 5, month))
    if any(w in q for w in ("categor", "breakdown", "spend", "spent", "summary")):
        return f"Your spending by category{when}:\n\n" + bullets(finance.spending_by_category(txns, month))

    scores = [(sum(k in q for k in keys), answer) for keys, answer in FAQ]
    best, answer = max(scores)
    if best:
        return answer
    return ("I can only answer money and app questions right now, because the AI is off. With the AI on "
            "(GROQ_API_KEY in Streamlit Secrets) I can answer general questions too. Try things like \"How much did I spend on food in October?\", \"Where did I spend "
            "the most?\", \"How much did I save?\" or questions about privacy and uploading statements.")

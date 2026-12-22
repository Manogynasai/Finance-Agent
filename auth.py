# auth.py
# Create account / login, with passwords stored as salted hashes in a small SQLite file.
# Each user also gets their own folder for their statement, so users can't see each other's data.

import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import time

DB = "users.db"
DATA_DIR = "user_data"


def _db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS accounts "
                "(email TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, salt TEXT, hash TEXT)")
    # extra profile details, added later from Settings
    columns = [row[1] for row in con.execute("PRAGMA table_info(accounts)")]
    for col in ("gender", "city", "monthly_budget", "statement_currency", "middle_name", "street", "building",
                "state", "zipcode", "country", "tour_done"):
        if col not in columns:
            con.execute(f"ALTER TABLE accounts ADD COLUMN {col} TEXT DEFAULT ''")
    return con


def _hash(password, salt):
    # pbkdf2 is slow on purpose, which makes guessing passwords expensive
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def password_problem(password):
    """Returns what's wrong with the password, or None if it's fine."""
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"\d", password):
        return "Password must contain at least one number"
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must contain at least one special character (like ! @ # $)"
    return None


def create_account(first_name, last_name, email, password):
    """Returns an error message, or None if it worked. The email is the username."""
    email = email.strip().lower()
    if not first_name.strip() or not last_name.strip():
        return "Please enter your first and last name"
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", email):
        return "Please enter a valid email"
    problem = password_problem(password)
    if problem:
        return problem
    salt = secrets.token_hex(16)
    with _db() as con:
        try:
            con.execute("INSERT INTO accounts (email, first_name, last_name, salt, hash) VALUES (?, ?, ?, ?, ?)",
                        (email, first_name.strip(), last_name.strip(), salt, _hash(password, salt)))
        except sqlite3.IntegrityError:
            return "An account with this email already exists"
    return None


def login(email, password):
    """Returns the user's first name if the login is right, otherwise None."""
    with _db() as con:
        row = con.execute("SELECT first_name, salt, hash FROM accounts WHERE email = ?",
                          (email.strip().lower(),)).fetchone()
    if row and secrets.compare_digest(_hash(password, row[1]), row[2]):
        return row[0]
    return None


PROFILE_FIELDS = ("first_name", "middle_name", "last_name", "gender", "street", "building", "city", "state",
                  "zipcode", "country", "monthly_budget", "statement_currency", "tour_done")


def get_profile(email):
    with _db() as con:
        row = con.execute(f"SELECT {', '.join(PROFILE_FIELDS)} FROM accounts WHERE email = ?",
                          (email.strip().lower(),)).fetchone()
    return dict(zip(PROFILE_FIELDS, row)) if row else {}


def update_profile(email, **details):
    """Save details from the Settings page. Only the fields in PROFILE_FIELDS can be changed."""
    details = {k: str(v).strip() for k, v in details.items() if k in PROFILE_FIELDS}
    if not details.get("first_name", "x") or not details.get("last_name", "x"):
        return "First and last name can't be empty"
    with _db() as con:
        for field, value in details.items():
            con.execute(f"UPDATE accounts SET {field} = ? WHERE email = ?", (value, email.strip().lower()))
    return None


def change_email(old_email, new_email, password):
    """Change the email you log in with. Your statements and photo move with you.
    Needs your current password, so nobody else can take over the account."""
    old, new = old_email.strip().lower(), new_email.strip().lower()
    if old == new:
        return None
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", new):
        return "Please enter a valid email"
    if not login(old, password):
        return "Your current password is wrong, so the email wasn't changed"
    with _db() as con:
        if con.execute("SELECT 1 FROM accounts WHERE email = ?", (new,)).fetchone():
            return "Another account already uses this email"
        con.execute("UPDATE accounts SET email = ? WHERE email = ?", (new, old))
    old_folder, new_folder = user_folder(old), user_folder(new)
    shutil.rmtree(new_folder)  # nobody owns it (just made by user_folder(), or left by a deleted account)
    os.rename(old_folder, new_folder)
    return None


def save_photo(email, data):
    """Saves a profile photo (made small and square). Returns an error message or None."""
    from PIL import Image, ImageOps
    import io
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        return "That file isn't a picture we can read. Try a JPG or PNG."
    img = ImageOps.fit(img, (256, 256))
    img.save(os.path.join(user_folder(email), "photo.jpg"), quality=85)
    return None


def photo_path(email):
    path = os.path.join(user_folder(email), "photo.jpg")
    return path if os.path.exists(path) else None


def remove_photo(email):
    if photo_path(email):
        os.remove(photo_path(email))


def user_folder(email):
    """The only folder this user's statement is saved in or read from.
    The folder name is a hash of the email, so it can't be used to reach someone else's folder."""
    name = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:20]
    folder = os.path.join(DATA_DIR, name)
    os.makedirs(folder, exist_ok=True)
    return folder


# ---------- statements history ----------
# Every upload is kept in a folder named after its bank, inside this user's own folder:
#   user_data/<user>/history/SBI/20261222-064402.csv   (+ a small .json with the file name and upload time)
# active.txt says which statement the dashboard is showing.

def _history_dir(username):
    return os.path.join(user_folder(username), "history")


def _safe(name):
    return re.sub(r"[^A-Za-z0-9 ._-]", "", name).strip() or "Other bank"


def _move_old_statement(username):
    """Accounts from before the history existed had one statement.csv/.pdf. Put it in the history."""
    for ext in (".pdf", ".csv"):
        old = os.path.join(user_folder(username), "statement" + ext)
        if os.path.exists(old):
            with open(old, "rb") as f:
                data = f.read()
            os.remove(old)
            save_statement(username, "statement" + ext, data, "My bank", "my earlier statement" + ext)


def save_statement(username, filename, data, bank="", original_name=""):
    """Saves a statement in its bank's folder (made the first time) and makes it the one shown."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".pdf", ".csv"):
        raise ValueError("only PDF or CSV")
    folder = os.path.join(_history_dir(username), _safe(bank))
    os.makedirs(folder, exist_ok=True)
    now = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
    path = os.path.join(folder, stamp + ext)
    n = 1
    while os.path.exists(path):  # two uploads in the same second
        path = os.path.join(folder, f"{stamp}-{n}{ext}")
        n += 1
    with open(path, "wb") as f:
        f.write(data)
    with open(os.path.splitext(path)[0] + ".json", "w") as f:
        json.dump({"name": original_name or filename, "bank": bank or "Other bank", "uploaded": now}, f)
    _set_active(username, path)
    return path


def _set_active(username, path):
    with open(os.path.join(user_folder(username), "active.txt"), "w") as f:
        f.write(os.path.relpath(path, user_folder(username)) if path else "")


def statement_history(username):
    """{bank: [ {path, name, uploaded}, newest first ]} for this user."""
    _move_old_statement(username)
    history = {}
    root = _history_dir(username)
    if not os.path.isdir(root):
        return history
    for bank_folder in sorted(os.listdir(root)):
        items = []
        for file in os.listdir(os.path.join(root, bank_folder)):
            if file.endswith((".csv", ".pdf")):
                path = os.path.join(root, bank_folder, file)
                try:
                    with open(os.path.splitext(path)[0] + ".json") as f:
                        info = json.load(f)
                except (OSError, ValueError):
                    info = {"name": file, "bank": bank_folder, "uploaded": os.path.getmtime(path)}
                items.append(dict(info, path=path))
        if items:
            history[items[0]["bank"]] = sorted(items, key=lambda i: -i["uploaded"])
    return history


def _inside_history(username, path):
    root = os.path.realpath(_history_dir(username))
    return os.path.realpath(path).startswith(root + os.sep)


def open_statement(username, path):
    """Show this statement from the history on the dashboard."""
    if _inside_history(username, path) and os.path.exists(path):
        _set_active(username, path)


def delete_from_history(username, path):
    if not _inside_history(username, path):
        return
    for file in (path, os.path.splitext(path)[0] + ".json"):
        if os.path.exists(file):
            os.remove(file)
    folder = os.path.dirname(path)
    if not [f for f in os.listdir(folder) if f.endswith((".csv", ".pdf"))]:
        shutil.rmtree(folder)  # last statement of this bank: remove the bank's folder too
    _pick_active_again(username)


def delete_bank(username, bank):
    for item in statement_history(username).get(bank, []):
        delete_from_history(username, item["path"])


def _pick_active_again(username):
    """If the statement being shown was deleted, show the newest one left (or none)."""
    if statement_path(username):
        return
    newest = [i for items in statement_history(username).values() for i in items]
    _set_active(username, max(newest, key=lambda i: i["uploaded"])["path"] if newest else "")


def statement_path(username):
    """The statement this user is looking at, or None if they haven't uploaded one."""
    _move_old_statement(username)
    try:
        with open(os.path.join(user_folder(username), "active.txt")) as f:
            rel = f.read().strip()
    except OSError:
        return None
    path = os.path.join(user_folder(username), rel)
    return path if rel and os.path.exists(path) and _inside_history(username, path) else None


def delete_statement(username):
    """Delete the statement being shown (the 'Delete my statement' button)."""
    path = statement_path(username)
    if path:
        delete_from_history(username, path)


# ---------- cash spent by hand ----------
# Kept in this user's own folder as cash.json. They're added to every statement you look at.

def cash_path(username):
    return os.path.join(user_folder(username), "cash.json")


def cash_entries(username):
    try:
        with open(cash_path(username)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _cash_entry(date, amount, spent_on, category, paid_with, location, currency):
    """Checks the details and returns (entry, None), or (None, error message)."""
    if not date:
        return None, "Please pick the date"
    if not currency:
        return None, "Please pick the currency"
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        return None, "Please enter the amount"
    if amount <= 0:
        return None, "The amount must be more than 0"
    return {"date": str(date), "amount": amount, "currency": currency,
            "spent_on": (spent_on or "").strip()[:80] or "Cash spending", "category": category or "Other",
            "paid_with": paid_with or "Cash", "location": (location or "").strip()[:120]}, None


def _save_cash(username, entries):
    with open(cash_path(username), "w") as f:
        json.dump(sorted(entries, key=lambda e: e["date"]), f, indent=1)


def add_cash(username, date, amount, spent_on="", category="Other", paid_with="Cash", location="", currency="INR"):
    """Returns an error message, or None if it was saved. date is 'YYYY-MM-DD'.
    Date, amount and currency are needed; the rest is optional."""
    entry, error = _cash_entry(date, amount, spent_on, category, paid_with, location, currency)
    if error:
        return error
    _save_cash(username, cash_entries(username) + [dict(entry, id="CASH-" + secrets.token_hex(3).upper())])
    return None


def update_cash(username, entry_id, date, amount, spent_on="", category="Other", paid_with="Cash", location="",
                currency="INR"):
    """Edit one entry (it keeps its ID). Returns an error message, or None if it was saved."""
    entries = cash_entries(username)
    if entry_id not in [e["id"] for e in entries]:
        return "That entry doesn't exist any more"
    entry, error = _cash_entry(date, amount, spent_on, category, paid_with, location, currency)
    if error:
        return error
    _save_cash(username, [dict(entry, id=entry_id) if e["id"] == entry_id else e for e in entries])
    return None


def delete_cash(username, entry_id=None):
    """Delete one entry by its ID, or all of them when entry_id is None."""
    _save_cash(username, [e for e in cash_entries(username) if entry_id and e["id"] != entry_id])


# ---------- forgot password ----------
LINK_MINUTES = 30


def _resets():
    con = _db()
    con.execute("CREATE TABLE IF NOT EXISTS reset_links (token_hash TEXT PRIMARY KEY, email TEXT, expires REAL)")
    return con


def _token_hash(token):
    return hashlib.sha256(token.strip().encode()).hexdigest()


def start_reset(email):
    """Makes a secret token for the reset link and returns it, or None if there's no such account.
    Only a hash of the token is saved. The link works once, for 30 minutes."""
    email = email.strip().lower()
    if not get_profile(email):
        return None
    token = secrets.token_urlsafe(32)
    with _resets() as con:
        con.execute("DELETE FROM reset_links WHERE email = ?", (email,))  # only the newest link works
        con.execute("INSERT INTO reset_links VALUES (?, ?, ?)", (_token_hash(token), email, time.time() + LINK_MINUTES * 60))
    return token


def reset_email(token):
    """The account a reset link belongs to, or None if the link is wrong, used or expired."""
    with _resets() as con:
        row = con.execute("SELECT email, expires FROM reset_links WHERE token_hash = ?", (_token_hash(token),)).fetchone()
    return row[0] if row and time.time() < row[1] else None


def finish_reset(token, new_password):
    """Sets the new password. Returns an error message, or None if it worked."""
    email = reset_email(token)
    if not email:
        return "This reset link has expired or was already used. Please ask for a new one."
    problem = password_problem(new_password)
    if problem:
        return problem
    salt = secrets.token_hex(16)
    with _resets() as con:
        con.execute("UPDATE accounts SET salt = ?, hash = ? WHERE email = ?", (salt, _hash(new_password, salt), email))
        con.execute("DELETE FROM reset_links WHERE email = ?", (email,))  # the link can't be used again
    return None

# auth.py
# Create account / login, with passwords stored as salted hashes in a small SQLite file.
# Each user also gets their own folder for their statement, so users can't see each other's data.

import hashlib
import os
import re
import secrets
import sqlite3

DB = "users.db"
DATA_DIR = "user_data"


def _db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS accounts "
                "(email TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, salt TEXT, hash TEXT)")
    # extra profile details, added later from Settings
    columns = [row[1] for row in con.execute("PRAGMA table_info(accounts)")]
    for col in ("gender", "city", "monthly_budget", "statement_currency"):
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


PROFILE_FIELDS = ("first_name", "last_name", "gender", "city", "monthly_budget", "statement_currency")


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


def user_folder(email):
    """The only folder this user's statement is saved in or read from.
    The folder name is a hash of the email, so it can't be used to reach someone else's folder."""
    name = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:20]
    folder = os.path.join(DATA_DIR, name)
    os.makedirs(folder, exist_ok=True)
    return folder


def save_statement(username, filename, data):
    delete_statement(username)  # keep only one statement per user
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".pdf", ".csv"):
        raise ValueError("only PDF or CSV")
    path = os.path.join(user_folder(username), "statement" + ext)
    with open(path, "wb") as f:
        f.write(data)
    return path


def statement_path(username):
    """This user's statement, or None if they haven't uploaded one."""
    for ext in (".pdf", ".csv"):
        path = os.path.join(user_folder(username), "statement" + ext)
        if os.path.exists(path):
            return path
    return None


def delete_statement(username):
    for ext in (".pdf", ".csv"):
        path = os.path.join(user_folder(username), "statement" + ext)
        if os.path.exists(path):
            os.remove(path)

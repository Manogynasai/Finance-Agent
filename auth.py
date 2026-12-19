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
    con.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt TEXT, hash TEXT)")
    return con


def _hash(password, salt):
    # pbkdf2 is slow on purpose, which makes guessing passwords expensive
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def create_account(username, password):
    """Returns an error message, or None if it worked."""
    if not re.fullmatch(r"[a-zA-Z0-9_]{3,20}", username):
        return "Username must be 3-20 letters, numbers or _"
    if len(password) < 8:
        return "Password must be at least 8 characters"
    salt = secrets.token_hex(16)
    with _db() as con:
        try:
            con.execute("INSERT INTO users VALUES (?, ?, ?)", (username.lower(), salt, _hash(password, salt)))
        except sqlite3.IntegrityError:
            return "That username is taken"
    return None


def login(username, password):
    with _db() as con:
        row = con.execute("SELECT salt, hash FROM users WHERE username = ?", (username.lower(),)).fetchone()
    return row is not None and secrets.compare_digest(_hash(password, row[0]), row[1])


def user_folder(username):
    """The only folder this user's statement is saved in or read from."""
    if not re.fullmatch(r"[a-zA-Z0-9_]{3,20}", username):
        raise ValueError("bad username")
    folder = os.path.join(DATA_DIR, username.lower())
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

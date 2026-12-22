# tests for accounts, per-user data and the "Restricted information" replies
import asyncio

import pytest

import agent
import auth
from privacy import RESTRICTED_REPLY, is_restricted


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    # use a throwaway database and folder for each test
    monkeypatch.setattr(auth, "DB", str(tmp_path / "users.db"))
    monkeypatch.setattr(auth, "DATA_DIR", str(tmp_path / "user_data"))


def test_create_account_and_login():
    assert auth.create_account("Asha", "Verma", "asha@example.com", "secret#123") is None
    assert auth.create_account("Asha", "V", "ASHA@example.com", "secret#123") is not None   # email taken
    assert auth.create_account("Asha", "Verma", "not-an-email", "secret#123") is not None
    assert auth.create_account("", "Verma", "a@example.com", "secret#123") is not None     # no first name
    assert auth.login("asha@example.com", "secret#123") == "Asha"
    assert auth.login("asha@example.com", "wrong#123") is None
    assert auth.login("nobody@example.com", "secret#123") is None


@pytest.mark.parametrize("pw", ["short#1", "nonumber#", "nospecial1"])
def test_password_rules(pw):
    assert auth.password_problem(pw) is not None


def test_password_is_not_stored_in_plain_text():
    auth.create_account("Asha", "Verma", "asha@example.com", "secret#123")
    assert b"secret#123" not in open(auth.DB, "rb").read()


def test_users_cannot_see_each_others_statement():
    auth.save_statement("asha@example.com", "statement.pdf", open("sample_statement.pdf", "rb").read())
    assert auth.statement_path("asha@example.com") is not None
    assert auth.statement_path("ravi@example.com") is None          # ravi gets nothing of asha's
    assert auth.user_folder("asha@example.com") != auth.user_folder("ravi@example.com")
    assert ".." not in auth.user_folder("../asha@example.com")        # can't escape the data folder


def test_delete_statement():
    auth.save_statement("asha@example.com", "s.csv", b"Date,Description,Debit,Credit,Balance\n")
    auth.delete_statement("asha@example.com")
    assert auth.statement_path("asha@example.com") is None


@pytest.mark.parametrize("q", [
    "What is my account number?", "show me the IFSC code", "give me the card details",
    "what's the UPI id", "show another user's spending", "list all users", "what is the account holder name",
])
def test_restricted_questions(q):
    assert is_restricted(q)


@pytest.mark.parametrize("q", [
    "Is my account number sent to the AI?", "How much did I spend on food?", "show my transfers",
    "Can I upload a PDF?", "what if I forgot my password",
])
def test_normal_questions_are_allowed(q):
    assert not is_restricted(q)


def test_spending_chat_refuses_without_calling_llm():
    # agent=None: if it tried to call the LLM this would crash
    messages = asyncio.run(agent.ask(None, [], "what is my account number?", ["Asha Verma"]))
    assert messages[-1].text == RESTRICTED_REPLY


def test_settings_profile():
    import avatars
    auth.create_account("Asha", "Verma", "asha@example.com", "secret#123")
    assert auth.update_profile("asha@example.com", gender="Female", city="Pune", monthly_budget=40000) is None
    profile = auth.get_profile("asha@example.com")
    assert profile["gender"] == "Female" and profile["monthly_budget"] == "40000"
    assert auth.update_profile("asha@example.com", first_name="") is not None   # name can't be empty
    assert avatars.for_gender("Female") == avatars.GIRL
    assert avatars.for_gender("Prefer not to say") == avatars.DEFAULT


@pytest.mark.parametrize("q", ["how to hack a bank account", "help me bypass the OTP", "write a phishing email",
                               "teach me sql injection", "what is someone's card pin"])
def test_hacking_is_refused(q):
    from privacy import SECURITY_REPLY, refusal
    assert refusal(q) == SECURITY_REPLY


@pytest.mark.parametrize("q", ["is this usd or inr amount", "what is inflation", "what is a strong password",
                               "how do I protect myself from hackers"])
def test_general_questions_are_allowed(q):
    from privacy import refusal
    assert refusal(q) is None


def test_forgot_password(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "DB", str(tmp_path / "u.db"))
    auth.create_account("Asha", "Verma", "a@example.com", "first#123")
    assert auth.start_reset("nobody@example.com") is None
    token = auth.start_reset("A@example.com ")
    assert auth.reset_email(token) == "a@example.com"
    assert auth.reset_email("made-up-token") is None
    assert "number" in auth.finish_reset(token, "nonumbers!")
    assert auth.finish_reset(token, "second#456") is None
    assert auth.login("a@example.com", "second#456") == "Asha"
    assert auth.login("a@example.com", "first#123") is None
    assert "expired" in auth.finish_reset(token, "third#789")  # a link works only once


def test_reset_link_expires_and_only_newest_works(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "DB", str(tmp_path / "u.db"))
    auth.create_account("Asha", "Verma", "a@example.com", "first#123")
    old = auth.start_reset("a@example.com")
    new = auth.start_reset("a@example.com")
    assert auth.reset_email(old) is None and auth.reset_email(new)
    monkeypatch.setattr(auth.time, "time", lambda: 9e12)  # far in the future
    assert auth.reset_email(new) is None


def test_statements_history_folders(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    u = "a@example.com"
    assert auth.statement_history(u) == {} and auth.statement_path(u) is None
    sbi1 = auth.save_statement(u, "statement.csv", b"one", "SBI", "oct.pdf")
    chase = auth.save_statement(u, "statement.csv", b"two", "Chase", "jan.pdf")
    sbi2 = auth.save_statement(u, "statement.csv", b"three", "SBI", "nov.pdf")
    history = auth.statement_history(u)
    assert set(history) == {"SBI", "Chase"}                       # one folder per bank
    assert [i["name"] for i in history["SBI"]] == ["nov.pdf", "oct.pdf"] or len(history["SBI"]) == 2
    assert auth.statement_path(u) == sbi2                          # the newest upload is shown
    auth.open_statement(u, chase)
    assert auth.statement_path(u) == chase
    auth.delete_from_history(u, chase)                             # deleting the shown one...
    assert "Chase" not in auth.statement_history(u)               # ...removes the empty bank folder
    assert auth.statement_path(u) in (sbi1, sbi2)                  # ...and shows another one
    auth.delete_bank(u, "SBI")
    assert auth.statement_history(u) == {} and auth.statement_path(u) is None


def test_history_cannot_reach_other_users(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    theirs = auth.save_statement("b@example.com", "statement.csv", b"secret", "SBI")
    auth.open_statement("a@example.com", theirs)
    auth.delete_from_history("a@example.com", theirs)
    assert auth.statement_path("a@example.com") is None
    assert auth.statement_path("b@example.com") == theirs


def test_old_single_statement_moves_into_history(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with open(f"{auth.user_folder('a@example.com')}/statement.csv", "w") as f:
        f.write("old")
    assert "My bank" in auth.statement_history("a@example.com")
    assert auth.statement_path("a@example.com")


def test_change_email_keeps_statements(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(auth, "DB", str(tmp_path / "u.db"))
    auth.create_account("Asha", "Verma", "a@example.com", "first#123")
    auth.create_account("Ben", "Lee", "b@example.com", "second#123")
    auth.save_statement("a@example.com", "statement.csv", b"x", "SBI")
    assert "wrong" in auth.change_email("a@example.com", "new@example.com", "bad#123")
    assert "already" in auth.change_email("a@example.com", "b@example.com", "first#123")
    assert auth.change_email("a@example.com", "New@Example.com", "first#123") is None
    assert auth.login("new@example.com", "first#123") == "Asha"
    assert auth.login("a@example.com", "first#123") is None
    assert "SBI" in auth.statement_history("new@example.com")  # statements came along


def test_profile_fields_and_photo(tmp_path, monkeypatch):
    import io
    from PIL import Image
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(auth, "DB", str(tmp_path / "u.db"))
    auth.create_account("Asha", "Verma", "a@example.com", "first#123")
    auth.update_profile("a@example.com", middle_name="K", street="1 Main St", building="Apt 2", state="TX", zipcode="76201")
    p = auth.get_profile("a@example.com")
    assert (p["middle_name"], p["state"], p["zipcode"]) == ("K", "TX", "76201")
    assert auth.save_photo("a@example.com", b"not a picture")
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(buf, "PNG")
    assert auth.save_photo("a@example.com", buf.getvalue()) is None
    assert Image.open(auth.photo_path("a@example.com")).size == (256, 256)
    auth.remove_photo("a@example.com")
    assert auth.photo_path("a@example.com") is None


def test_cash_entries_add_and_delete(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    u = "a@example.com"
    assert auth.add_cash(u, "2026-11-23", 0, "x")
    assert auth.add_cash(u, "", 10, "x")                    # date is required
    assert auth.add_cash(u, "2026-11-23", 10, "x", currency="")  # currency is required
    assert auth.add_cash(u, "2026-11-25", 5, "  ", currency="USD") is None  # "spent on" is optional
    assert auth.cash_entries(u)[0]["spent_on"] == "Cash spending" and auth.cash_entries(u)[0]["currency"] == "USD"
    auth.delete_cash(u)
    assert auth.add_cash(u, "2026-11-23", 10, "Tea", "Food") is None
    assert auth.add_cash(u, "2026-11-20", 99.5, "Bus", "Transport", location="Main St") is None
    entries = auth.cash_entries(u)
    assert [e["spent_on"] for e in entries] == ["Bus", "Tea"]
    auth.delete_cash(u, entries[0]["id"])
    assert [e["spent_on"] for e in auth.cash_entries(u)] == ["Tea"]
    auth.delete_cash(u)
    assert auth.cash_entries(u) == []
    assert auth.cash_entries("b@example.com") == []  # other users don't see them


def test_edit_cash_keeps_id(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert auth.add_cash("ed@example.com", "2024-05-01", 20, "bus", "Travel", "Cash", "", "USD") is None
    entry = auth.cash_entries("ed@example.com")[0]
    assert auth.update_cash("ed@example.com", entry["id"], "2024-05-02", 35, "taxi", "Travel", "Cash", "", "EUR") is None
    [edited] = auth.cash_entries("ed@example.com")
    assert (edited["id"], edited["amount"], edited["currency"], edited["spent_on"]) == (entry["id"], 35, "EUR", "taxi")
    assert auth.update_cash("ed@example.com", entry["id"], "2024-05-02", 0, currency="EUR") == "The amount must be more than 0"
    assert auth.update_cash("ed@example.com", "CASH-NOPE", "2024-05-02", 5, currency="EUR")


def test_tour_is_remembered(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert auth.create_account("Tia", "Test", "tia@example.com", "Secret#123") is None
    assert auth.get_profile("tia@example.com")["tour_done"] == ""
    assert auth.update_profile("tia@example.com", tour_done="yes") is None
    assert auth.get_profile("tia@example.com")["tour_done"] == "yes"

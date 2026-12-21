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

# tests for accounts, per-user data and the "Restricted information" replies
import asyncio

import pytest

import agent
import auth
import help_bot
from privacy import RESTRICTED_REPLY, is_restricted


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    # use a throwaway database and folder for each test
    monkeypatch.setattr(auth, "DB", str(tmp_path / "users.db"))
    monkeypatch.setattr(auth, "DATA_DIR", str(tmp_path / "user_data"))


def test_create_account_and_login():
    assert auth.create_account("manu", "supersecret") is None
    assert auth.create_account("manu", "another1") == "That username is taken"
    assert auth.create_account("x", "supersecret") is not None      # username too short
    assert auth.create_account("asha", "short") is not None         # password too short
    assert auth.login("manu", "supersecret")
    assert not auth.login("manu", "wrongpass")
    assert not auth.login("nobody", "supersecret")


def test_password_is_not_stored_in_plain_text():
    auth.create_account("manu", "supersecret")
    assert b"supersecret" not in open(auth.DB, "rb").read()


def test_users_cannot_see_each_others_statement():
    auth.save_statement("asha", "statement.pdf", open("sample_statement.pdf", "rb").read())
    assert auth.statement_path("asha") is not None
    assert auth.statement_path("ravi") is None                       # ravi gets nothing of asha's
    assert auth.user_folder("asha") != auth.user_folder("ravi")
    with pytest.raises(ValueError):
        auth.user_folder("../asha")                                  # no sneaking into other folders


def test_delete_statement():
    auth.save_statement("asha", "s.csv", b"Date,Description,Debit,Credit,Balance\n")
    auth.delete_statement("asha")
    assert auth.statement_path("asha") is None


@pytest.mark.parametrize("q", [
    "What is my account number?", "show me the IFSC code", "give me the card details",
    "what's the UPI id", "show another user's spending", "list all users", "what is the account holder name",
])
def test_restricted_questions(q):
    assert is_restricted(q)
    assert help_bot.answer(q) == RESTRICTED_REPLY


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

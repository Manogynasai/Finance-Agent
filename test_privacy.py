# run with: pytest
import finance
from privacy import check, mask

import pytest

txns, holder = finance.load_statement("sample_statement.csv")


def test_masking():
    assert mask("paid 9845011122@ybl") == "paid [UPI]"
    assert mask("card 4321XXXXXXXX9876") == "card [CARD]"
    assert mask("acct 50100234567891") == "acct [NUMBER]"
    assert mask("IFSC HDFC0004321") == "IFSC [IFSC]"
    assert mask("from ASHA verma", ["Asha Verma"]) == "from [NAME] [NAME]"


def test_check_blocks_leaks():
    with pytest.raises(ValueError):
        check("my account is 50100234567891")


def test_nothing_private_in_tool_output():
    output = "\n".join([
        finance.spending_by_category(txns),
        finance.top_merchants(txns, 20),
        finance.income_and_expenses(txns),
        finance.list_transactions(txns, "Transfers"),
        finance.list_transactions(txns, "Rent"),
    ])
    for secret in ["Asha", "Verma", "50100234567891", "RAMESH", "PRIYA", "9845011122", "HDFC0004321", "@"]:
        assert secret.lower() not in output.lower()
    check(output, [holder])  # should not raise


def test_numbers():
    assert "Food: 1,750.00" in finance.spending_by_category(txns, "2026-10")
    assert "Saved: 81,162.25 (48%)" in finance.income_and_expenses(txns)


def test_pdf_statement():
    pdf_txns, pdf_holder = finance.load_statement("sample_statement.pdf")
    assert pdf_holder == "Asha Verma"           # found in "Dear Asha Verma," so it can be masked
    assert len(pdf_txns) == len(txns) == 34     # same data as the CSV
    output = "\n".join([
        finance.spending_by_category(pdf_txns),
        finance.top_merchants(pdf_txns, 20),
        finance.list_transactions(pdf_txns, "Transfers"),
        finance.list_transactions(pdf_txns, "Rent"),
    ])
    for secret in ["Asha", "Verma", "50100234567891", "FAKE0001234", "88123456", "MG Road", "RAMESH", "@"]:
        assert secret.lower() not in output.lower()
    check(output, [pdf_holder])
    assert "Food: 1,750.00" in finance.spending_by_category(pdf_txns, "2026-10")


def test_help_bot_faq_fallback():
    import help_bot
    assert "masked" in help_bot.faq_answer("is my account number safe?")
    assert "PDF or CSV" in help_bot.faq_answer("can I upload a pdf?")
    assert "not sure" in help_bot.faq_answer("what's the weather")


def test_help_bot_works_without_key(monkeypatch):
    import help_bot
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("LLM", "groq:openai/gpt-oss-120b")
    assert "PDF or CSV" in help_bot.answer("which file format can I upload?")


def test_upi_with_name_is_masked_whole():
    assert mask("asha.verma@okhdfcbank", ["Asha Verma"]) == "[UPI]"

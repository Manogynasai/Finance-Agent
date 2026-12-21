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


def test_built_in_answers():
    import help_bot
    assert "1,750.00 on Food in October 2026" in help_bot.simple_answer("food spending in october?", txns)
    assert "Saved: 49,035.00" in help_bot.simple_answer("how much did I save in november", txns)
    assert "Rent: 44,000.00" in help_bot.simple_answer("where did I spend the most?", txns)
    assert "masked" in help_bot.simple_answer("is my account number safe?", txns)
    assert "PDF or CSV" in help_bot.simple_answer("can I upload a pdf?", txns)
    assert "34 transactions" in help_bot.simple_answer("I have uploaded my statement, check it", txns)


def test_upi_with_name_is_masked_whole():
    assert mask("asha.verma@okhdfcbank", ["Asha Verma"]) == "[UPI]"


def test_charts_build():
    import charts
    for fig in (charts.income_vs_spending(txns), charts.category_donut(txns),
                charts.spending_pace(txns), charts.top_merchants(txns)):
        assert fig.data  # each chart has something to draw
    labels = list(charts.category_donut(txns).data[0].labels)
    assert labels[0] == "Rent" and labels[-1] == "Other"   # fixed order, small ones folded


def test_filter_period_and_currency():
    import datetime
    import currency
    assert len(finance.filter_period(txns, "Month", ("October", 2026))) == 18
    assert len(finance.filter_period(txns, "Year", "2026")) == 34
    assert len(finance.filter_period(txns, "Up to a date", datetime.date(2026, 10, 31))) == 18
    mondays = finance.filter_period(txns, "Day", "Monday")
    assert mondays and all(datetime.date.fromisoformat(t["date"]).weekday() == 0 for t in mondays)
    rate, _ = currency.get_rate("INR", "USD")
    assert 0 < rate < 1
    assert currency.fmt(1750, "INR") == "₹1,750.00"

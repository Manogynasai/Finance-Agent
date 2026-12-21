# Fake statements laid out like different banks (made by make_test_pdfs.py). All data is made up.
import pytest

import finance
import reader


def read(name, password=""):
    return reader.read_statement(f"test_statements/{name}", name, password)


def test_sbi_style_txn_date_and_wrapped_descriptions():
    rows, header = read("sbi_style.pdf")
    assert len(rows) == 4
    assert rows[0] == {"Date": "01/10/2026", "Description": "BY TRANSFER-NEFT*ACME TECH*SALARY",
                       "Location": "", "Debit": "", "Credit": "85000.00"}
    assert "RAHUL MEHTA" in rows[2]["Description"]
    assert finance.find_bank(header) == "SBI" and finance.find_name(header) == "RAVI KUMAR"


def test_hdfc_style_narration_withdrawal_deposit_short_years():
    rows, header = read("hdfc_style.pdf")
    assert [r["Date"] for r in rows] == ["01/10/2026", "04/10/2026", "06/10/2026"]
    assert rows[1]["Debit"] == "780.00" and rows[1]["Description"].endswith("427812345681-Dinner")
    assert rows[2]["Credit"] == "600.00"
    assert finance.find_bank(header) == "HDFC Bank"
    assert finance.other_person(rows[2]["Description"]) == "Priya Sharma"


def test_icici_style_amount_and_dr_cr_column_with_password():
    with pytest.raises(reader.NeedsPassword):
        read("icici_style_locked.pdf")
    with pytest.raises(reader.NeedsPassword):
        read("icici_style_locked.pdf", "wrong")
    rows, header = read("icici_style_locked.pdf", "meera1990")
    assert (rows[0]["Debit"], rows[1]["Credit"]) == ("3499.00", "312.00")
    assert rows[0]["Date"] == "02/10/2026"
    assert finance.find_bank(header) == "ICICI Bank"


def test_text_only_pdf_uses_balance_to_tell_in_from_out():
    rows, header = read("text_only.pdf")
    assert [(r["Debit"], r["Credit"]) for r in rows] == [("2310.50", ""), ("", "50000.00"), ("320.00", "")]
    assert finance.find_bank(header) == "Axis Bank"


def test_dates_and_amounts():
    assert reader.parse_date("01-Oct-2026") == reader.parse_date("1 Oct 2026") == "01/10/2026"
    assert reader.parse_date("2026-10-01") == reader.parse_date("01.10.26") == "01/10/2026"
    assert reader.parse_date("Opening balance") is None
    assert reader.parse_amount("1,23,456.50 Cr") == (123456.5, "cr")
    assert reader.parse_amount("(500.00)") == (-500.0, None)
    assert reader.parse_amount("") == (None, None)


def test_csv_with_other_column_names():
    text = "Some Bank\nValue Date,Particulars,Withdrawals,Deposits,Balance\n05/10/2026,UPI/SWIGGY,450.00,,1000.00\n"
    rows, _ = reader.read_statement(text.encode(), "s.csv")
    assert rows[0]["Debit"] == "450.00"


def test_not_a_statement():
    with pytest.raises(reader.StatementError):
        reader.read_statement(b"hello,world\n1,2\n", "s.csv")


def test_tidy_copy_drops_account_number_and_loads(tmp_path):
    rows, header = read("sbi_style.pdf")
    tidy = reader.to_simple_csv(rows, finance.find_bank(header), finance.find_name(header))
    assert "12345678901" not in tidy and "SBIN0001234" not in tidy
    path = tmp_path / "statement.csv"
    path.write_text(tidy)
    txns, holder = finance.load_statement(str(path))
    assert len(txns) == 4 and holder == "RAVI KUMAR"
    assert finance.bank_of_statement(str(path)) == "SBI"


def test_us_style_month_first_no_year_negative_amounts():
    rows, header = read("us_style.pdf")
    assert [r["Date"] for r in rows] == ["15/03/2026", "17/03/2026", "20/03/2026", "22/03/2026", "01/04/2026", "02/04/2026"]
    assert [r["Credit"] or "-" + r["Debit"] for r in rows] == ["250.00", "-24.50", "-80.25", "-40.00", "-15.49", "1500.00"]
    assert finance.find_currency(header) == "USD"
    assert finance.other_person(rows[0]["Description"]) == "Alex Example"
    assert finance.other_person(rows[3]["Description"]) == "Sam"
    assert finance.categorize(rows[1]["Description"]) == ("Burger Barn", "Other") or \
        finance.categorize(rows[1]["Description"])[0] == "Burger Barn"
    assert finance.categorize(rows[2]["Description"]) == ("Wal-Mart", "Groceries")
    assert finance.card_purchase(rows[1]["Description"])[1] == "Springfield, IL"


def test_us_year_rolls_back_for_december_in_a_january_statement():
    reader.STYLE.update(reader.detect_style("December 20, 2025 through January 19, 2026 $5.00"))
    assert reader.parse_date("12/28 Card Purchase") == "28/12/2025"
    assert reader.parse_date("01/03 Card Purchase") == "03/01/2026"


def test_us_csv_with_full_dates():
    text = "Posted Date,Payee,Amount\n03/25/2026,STARBUCKS #12,-5.75\n03/26/2026,PAYROLL ACME,900.00\n"
    rows, header = reader.read_statement(text.encode(), "s.csv")
    assert rows[0] == {"Date": "25/03/2026", "Description": "STARBUCKS #12", "Location": "", "Debit": "5.75", "Credit": ""}
    assert rows[1]["Credit"] == "900.00"


def test_european_csv_comma_decimals():
    text = "Buchungstag;Text;Betrag\n".replace(";", ",")  # unknown German headers -> nothing without help
    text = 'Booking Date,Description,Amount\n05.03.2026,REWE Markt,"-1.234,50"\n'
    rows, _ = reader.read_statement(text.encode(), "s.csv")
    assert rows[0]["Date"] == "05/03/2026" and rows[0]["Debit"] == "1234.50"


def test_unknown_columns_use_ai_helper_with_names_only():
    text = "Buchungstag,Verwendungszweck,Betrag EUR\n05.03.2026,REWE Markt,-12.50\n06.03.2026,Gehalt,2000.00\n"
    with pytest.raises(reader.StatementError):
        reader.read_statement(text.encode(), "s.csv")
    seen = []

    def fake_ai(names):
        seen.append(names)
        return {"date": "Buchungstag", "description": "Verwendungszweck", "amount": "Betrag EUR"}

    rows, _ = reader.read_statement(text.encode(), "s.csv", ask_columns=fake_ai)
    assert seen == [["Buchungstag", "Verwendungszweck", "Betrag EUR"]]  # only the column names were shared
    assert (rows[0]["Debit"], rows[1]["Credit"]) == ("12.50", "2000.00")

import finance

TXNS, _ = finance.load_statement("sample_statement.csv")


def test_every_transaction_has_id_mode_and_location_field():
    for t in TXNS:
        assert t["id"] and t["mode"] in ("Online", "In person") and "location" in t


def test_ids_are_unique_and_pdf_matches_csv():
    assert len({t["id"] for t in TXNS}) == len(TXNS)
    pdf, _ = finance.load_statement("sample_statement.pdf")
    assert [t["id"] for t in pdf] == [t["id"] for t in TXNS]
    assert [t["location"] for t in pdf] == [t["location"] for t in TXNS]


def test_id_uses_upi_reference_but_never_account_numbers():
    assert finance.transaction_id("03/10/2026", "UPI/DR/427812345678/SWIGGY/x@icici/Food", "450") == "427812345678"
    bill = finance.transaction_id("08/10/2026", "BILLPAY/BESCOM ELECTRICITY/CA 1234567890", "1840")
    assert bill.startswith("TXN") and "1234567890" not in bill


def test_payment_mode():
    assert finance.payment_mode("ATM WDL SBI", "") == "In person"
    assert finance.payment_mode("UPI/DR/1/APOLLO", "Apollo Pharmacy, Bengaluru") == "In person"
    assert finance.payment_mode("UPI/DR/427812345678/SWIGGY", "") == "Online"


def test_shops_get_a_map_link():
    shop = next(t for t in TXNS if t["merchant"].lower().startswith("apollo"))
    place, link = finance.where(shop)
    assert "Apollo Pharmacy" in place and link.startswith("https://www.google.com/maps/search/")


def test_payments_to_people_never_get_a_location():
    for t in TXNS:
        if t["category"] == "Transfers":
            t2 = dict(t, location="12 Some Street, Bengaluru", mode="In person")  # even if a location sneaks in
            place, link = finance.where(t2, "Bengaluru")
            assert link is None and "Street" not in place


def test_online_payments_have_no_map():
    online = next(t for t in TXNS if t["mode"] == "Online" and t["type"] == "debit" and t["category"] != "Transfers")
    assert finance.where(online)[1] is None


def test_people_are_named_but_never_located():
    priya = [t for t in TXNS if t["person"] == "Priya Sharma"]
    assert {finance.where(t)[0] for t in priya} == {"Sent to Priya Sharma", "Received from Priya Sharma"}
    assert all(finance.where(t)[1] is None for t in priya)


def test_names_of_people_never_reach_the_ai():
    import privacy
    out = "\n".join([finance.list_transactions(TXNS, c) for c in ("Transfers", "Rent")]
                    + [finance.top_merchants(TXNS, 50), finance.spending_by_category(TXNS)])
    assert "Priya" not in out and "Ramesh" not in out


def test_exact_map_pin_from_coordinates():
    atm = next(t for t in TXNS if t["merchant"] == "ATM")
    place, link = finance.where(atm)
    assert place == "SBI ATM, MG Road, Bengaluru" and link.endswith("query=12.97556,77.60659")


def test_find_bank():
    assert finance.find_bank("STATE BANK OF INDIA\nAccount Statement") == "SBI"
    assert finance.find_bank("Account Number: 123\nIFSC: HDFC0001234") == "HDFC Bank"
    assert finance.find_bank("ICICI Bank Limited - statement") == "ICICI Bank"
    assert finance.bank_of_statement("sample_statement.pdf") == "Fake Bank Ltd"
    assert finance.bank_of_statement("sample_statement.csv") == "Fake Bank Ltd"


def test_calendar_periods():
    import datetime
    one_day = finance.filter_period(TXNS, "Date", datetime.date(2026, 10, 15))
    assert [t["merchant"] for t in one_day] == ["Apollo Pharmacy"]
    weds = finance.filter_period(TXNS, "Weekday", ("Wednesday", "October", 2026))
    assert weds and all(t["date"].startswith("2026-10") and
                        datetime.date.fromisoformat(t["date"]).weekday() == 2 for t in weds)
    assert finance.filter_period(TXNS, "Weekday", ("Wednesday", "May", 2024)) == []
    rng = finance.filter_period(TXNS, "Date range", (datetime.date(2026, 10, 1), datetime.date(2026, 10, 5)))
    assert all("2026-10-01" <= t["date"] <= "2026-10-05" for t in rng) and len(rng) >= 3



def test_cash_by_hand_is_not_counted_twice():
    # the sample has a 3,000 ATM withdrawal on 22 Nov 2026
    nov_out = sum(t["amount"] for t in TXNS if t["month"] == "2026-11" and t["type"] == "debit")
    entries = [{"id": "CASH-1", "date": "2026-11-23", "amount": 1200.0, "spent_on": "Vegetables",
                "category": "Groceries", "paid_with": "Cash", "location": ""}]
    merged = finance.add_cash_spending(TXNS, entries)
    nov = [t for t in merged if t["month"] == "2026-11" and t["type"] == "debit"]
    assert abs(sum(t["amount"] for t in nov) - nov_out) < 0.01          # money out unchanged...
    atm = next(t for t in nov if t["category"] == "Cash")
    assert atm["amount"] == 1800.0 and atm["spent_by_hand"] == 1200.0    # ...the ATM cash moved to Groceries
    veg = next(t for t in nov if t.get("manual"))
    assert veg["merchant"] == "Vegetables" and finance.where(veg) == ("Not given", None)
    # more cash than was withdrawn: only the extra is added to money out
    big = finance.add_cash_spending(TXNS, [dict(entries[0], amount=5000.0)])
    assert abs(sum(t["amount"] for t in big if t["month"] == "2026-11" and t["type"] == "debit") - (nov_out + 2000)) < 0.01
    # a month with no withdrawals: all of it is extra
    dec = finance.add_cash_spending(TXNS, [dict(entries[0], date="2026-12-01")])
    assert sum(t["amount"] for t in dec if t["month"] == "2026-12") == 1200.0
    assert len(TXNS) == len(finance.load_statement("sample_statement.csv")[0])  # original list not changed


def test_cash_for_the_ai_has_no_typed_text():
    entries = [{"id": "CASH-1", "date": "2026-11-23", "amount": 50.0, "spent_on": "Gift for Priya",
                "category": "Shopping", "paid_with": "Cash", "location": "12 Secret Lane"}]
    merged = finance.add_cash_spending(TXNS, entries, for_ai=True)
    out = finance.list_transactions(merged, "Shopping") + finance.top_merchants(merged, 50)
    assert "Priya" not in out and "Secret" not in out and "Cash: Shopping" in out


def test_cash_in_another_currency_is_converted():
    entries = [{"id": "CASH-1", "date": "2026-12-01", "amount": 10.0, "currency": "USD", "spent_on": "Lunch",
                "category": "Food"}, {"id": "CASH-2", "date": "2026-12-02", "amount": 100.0, "spent_on": "Tea",
                "category": "Food"}]
    converted = finance.cash_in_currency(entries, "INR", lambda a, b: (90.0, False))
    assert [e["amount"] for e in converted] == [900.0, 100.0]   # USD converted, no currency = statement's
    assert converted[0]["original"] == (10.0, "USD")

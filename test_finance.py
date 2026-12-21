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
            assert finance.where(t2, "Bengaluru") == ("Person-to-person (not shown)", None)


def test_online_payments_have_no_map():
    online = next(t for t in TXNS if t["mode"] == "Online" and t["type"] == "debit" and t["category"] != "Transfers")
    assert finance.where(online)[1] is None

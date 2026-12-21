import mailer


def test_reset_email_contains_the_link(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): pass
        def login(self, user, pw): pass
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    for name, value in {"SMTP_HOST": "smtp.example.com", "SMTP_USER": "app@example.com",
                        "SMTP_PASSWORD": "x", "APP_URL": "https://my-app.streamlit.app/"}.items():
        monkeypatch.setenv(name, value)
    assert mailer.email_ready()
    link = mailer.reset_link("abc123")
    assert link == "https://my-app.streamlit.app/?reset=abc123"
    mailer.send_reset_link("asha@example.com", "Asha", link)
    assert sent[0]["To"] == "asha@example.com" and link in sent[0].get_content()

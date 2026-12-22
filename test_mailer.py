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


def test_placeholder_settings_are_caught(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("APP_URL", "https://my-app.streamlit.app")
    monkeypatch.setenv("SMTP_USER", "your gmail")
    monkeypatch.setenv("SMTP_PASSWORD", "your 16-letter app password")
    assert "Gmail address" in mailer.settings_problem() and not mailer.email_ready()
    monkeypatch.setenv("SMTP_USER", "me@gmail.com")
    assert "app password" in mailer.settings_problem()
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    assert mailer.settings_problem() is None and mailer.email_ready()


def test_no_settings_means_demo_mode(monkeypatch):
    for name in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "APP_URL"):
        monkeypatch.delenv(name, raising=False)
    assert not mailer.email_set_up() and not mailer.email_ready()

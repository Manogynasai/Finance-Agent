# app.py
# The website. Run with: streamlit run app.py

import asyncio
import base64
import datetime
from zoneinfo import ZoneInfo
import html
import os
import re
import smtplib

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import auth
import avatars
import charts
import currency
import finance
import help_bot
import mailer
import places
import reader
from agent import ask, build_agent, guess_columns, missing_key
from privacy import refusal

st.set_page_config(page_title="Finance agent", page_icon="💸", layout="wide", initial_sidebar_state="collapsed")
# hide Streamlit's "Press Enter to submit form / apply" hints inside the boxes, they look cluttered
st.markdown("<style>[data-testid='InputInstructions'] {display: none}</style>", unsafe_allow_html=True)

# On Streamlit Cloud the key lives in Settings > Secrets. Copy it into the environment.
try:
    for name in ("LLM", "GROQ_API_KEY", "GOOGLE_API_KEY", *mailer.SETTINGS):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except Exception:
    pass  # no secrets file when running locally, .env is used instead

# ---------- login / create account ----------
def create_account_clicked():
    ss = st.session_state
    if ss.su_pw != ss.su_pw2:
        # passwords don't match: clear both and highlight them
        ss.su_pw, ss.su_pw2 = "", ""
        ss.su_error, ss.mismatch = "Passwords didn't match. Please type them again.", True
        return
    ss.mismatch = False
    ss.su_error = auth.create_account(ss.su_first, ss.su_last, ss.su_email, ss.su_pw)
    if not ss.su_error:
        ss.su_done = True
        ss.su_pw, ss.su_pw2 = "", ""
        ss.auth_tab, ss.login_email = "Login", ss.su_email.strip().lower()  # go to Login, email filled in


def page_title(title, subtitle):
    st.markdown(f"<h1 style='text-align:center'>{title}</h1>"
                f"<p style='text-align:center;font-size:1.15rem'>{subtitle}</p>", unsafe_allow_html=True)


def back_to_login():
    st.session_state.page = None
    st.query_params.clear()


def forgot_password_page():
    """Page 1: type your email, we send a reset link."""
    page_title("Forgot your password?", "Enter your account's email and we'll send you a reset link")
    _, middle, _ = st.columns([1, 1.4, 1])
    with middle, st.container(border=True):
        if st.session_state.get("demo_link"):
            # be honest: no email was sent in demo mode
            st.warning("Email sending isn't set up on this app yet, so no email was sent. "
                       "Here is the link the email would contain:")
            st.link_button("Open reset link", st.session_state.demo_link)
        elif st.session_state.get("link_sent"):
            st.success(f"Email sent! If {st.session_state.link_sent} has an account here, a reset link is on its way. "
                       "It works once, for 30 minutes. Check your spam folder too.")
            st.caption("No email after a few minutes? The account may not exist any more (the free hosting can "
                       "reset saved accounts when the app restarts). Create the account again and retry.")
        else:
            with st.form("forgot"):
                email = st.text_input("Email address", placeholder="you@example.com")
                st.caption("Use the email you signed up with.")
                if st.form_submit_button("Send reset link", type="primary", use_container_width=True) and email.strip():
                    st.session_state.demo_link = None
                    # check the email settings first, so a setup problem never shows "Email sent!"
                    if mailer.email_set_up() and (problem := mailer.settings_problem()):
                        st.error(f"Email isn't set up correctly: {problem} Fix it in Manage app → Settings → Secrets.")
                        st.stop()
                    token = auth.start_reset(email)
                    if token:
                        link = mailer.reset_link(token)
                        if mailer.email_ready():
                            try:
                                mailer.send_reset_link(email.strip().lower(), auth.get_profile(email)["first_name"], link)
                            except smtplib.SMTPAuthenticationError:
                                st.error("Gmail refused the login. Check SMTP_USER and SMTP_PASSWORD (it must be a "
                                         "16-letter app password, not your normal Gmail password).")
                                st.stop()
                            except Exception as e:
                                st.error(f"Couldn't send the email ({type(e).__name__}). Please try again later.")
                                st.stop()
                        else:
                            st.session_state.demo_link = link
                    st.session_state.link_sent = email.strip().lower()
                    st.rerun()
        if st.button("Back to login", on_click=back_to_login):
            st.rerun()
    st.stop()


def reset_password_page(token):
    """Page 2: opened from the link in the email. Choose a new password."""
    page_title("Reset your password", "Choose a new password for your account")
    _, middle, _ = st.columns([1, 1.4, 1])
    with middle, st.container(border=True):
        email = auth.reset_email(token)
        if not email:
            st.error("This reset link has expired or was already used. Please ask for a new one.")
        else:
            st.write(f"Account: **{email}**")
            with st.form("reset"):
                new_pw = st.text_input("Reset password", type="password")
                st.caption("Password must be at least 8 characters and contain a number and a special character (like ! @ # $).")
                new_pw2 = st.text_input("Re-type password", type="password")
                if st.form_submit_button("Save", type="primary", use_container_width=True):
                    if new_pw != new_pw2:
                        st.error("Passwords didn't match. Please type them again.")
                    elif error := auth.finish_reset(token, new_pw):
                        st.error(error)
                    else:
                        back_to_login()
                        st.session_state.reset_done = True
                        st.rerun()
        if st.button("Back to login", on_click=back_to_login):
            st.rerun()
    st.stop()


if "user" not in st.session_state:
    if st.query_params.get("reset"):        # opened from the link in the reset email
        reset_password_page(st.query_params["reset"])
    if st.session_state.get("page") == "forgot":
        forgot_password_page()
    page_title("Welcome to Our Finance Agent", "We are here to help you calculate your daily expenses")
    if st.session_state.get("mismatch"):
        # red border on both password boxes
        st.markdown("<style>.st-key-su_pw div[data-baseweb='input'], .st-key-su_pw2 div[data-baseweb='input']"
                    "{border-color: #e5484d !important; box-shadow: 0 0 0 2px #e5484d !important}</style>",
                    unsafe_allow_html=True)

    _, middle, _ = st.columns([1, 1.4, 1])  # keep the box in the middle, not the whole page
    with middle:
        with st.container(border=True):
            # a switch instead of st.tabs, so the page stays on Create Account after a mistake
            tab = st.segmented_control("Account", ["Login", "Create Account"], key="auth_tab",
                                       default="Login", label_visibility="collapsed") or "Login"
            if tab == "Login":
                if st.session_state.get("su_done"):
                    st.success("Account created! Log in with your email and password.")
                with st.form("login"):
                    email = st.text_input("Username", placeholder="Your email", key="login_email")
                    password = st.text_input("Password", type="password")
                    if st.form_submit_button("Login", type="primary", use_container_width=True):
                        first_name = auth.login(email, password)
                        if first_name:
                            st.session_state.user = email.strip().lower()
                            st.session_state.first_name = first_name
                            st.rerun()
                        else:
                            st.error("Wrong username or password")
                if st.session_state.get("reset_done"):
                    st.success("Password saved. Log in with your new password.")
                if st.button("Forgot password?", type="tertiary"):
                    st.session_state.page, st.session_state.link_sent, st.session_state.demo_link = "forgot", False, None
                    st.rerun()
            else:
                with st.form("signup"):
                    c1, c2 = st.columns(2)
                    c1.text_input("First name", key="su_first")
                    c2.text_input("Last name", key="su_last")
                    st.text_input("Email", key="su_email", placeholder="you@example.com")
                    st.text_input("Password", type="password", key="su_pw")
                    st.caption("Password must be at least 8 characters and contain a number and a special character (like ! @ # $).")
                    st.text_input("Re-type password", type="password", key="su_pw2")
                    st.form_submit_button("Create Account", type="primary", use_container_width=True,
                                          on_click=create_account_clicked)
                if st.session_state.get("su_error"):
                    st.error(st.session_state.su_error)
    st.stop()

user = st.session_state.user
profile = auth.get_profile(user)
if not profile:  # account no longer exists (e.g. the app was restarted on Streamlit Cloud)
    st.session_state.clear()
    st.rerun()
statement_cur = profile.get("statement_currency") or "INR"
st.session_state.setdefault("chat", [])     # what's shown in the chat bot
st.session_state.setdefault("history", [])  # what the AI remembers

# ---------- statement ----------
path = auth.statement_path(user) or "sample_statement.pdf"
try:
    txns, holder = finance.load_statement(path)
    bank = finance.bank_of_statement(path)
    # the currency written on the statement wins over the one picked in Settings
    statement_cur = finance.currency_of_statement(path) or statement_cur
    if statement_cur not in currency.CURRENCIES:
        statement_cur = "INR"
    # cash spent by hand, converted to the statement's currency, added on top as money out
    cash = finance.cash_in_currency(auth.cash_entries(user), statement_cur, currency.get_rate)
    txns = finance.add_cash_spending(txns, cash) if txns else txns
except Exception:
    txns, holder, bank = [], "", ""


# ---------- chat bot (opens from the robot button) ----------
def get_reply(question):
    if reply := refusal(question):
        return reply
    if missing_key() or not txns:
        return help_bot.simple_answer(question, txns)
    async def run():
        agent = await build_agent(path, statement_cur, auth.cash_path(user))
        return await ask(agent, st.session_state.history, question, [holder])
    try:
        st.session_state.history = asyncio.run(run())
        return st.session_state.history[-1].text
    except Exception as e:
        return (help_bot.simple_answer(question, txns) +
                f"\n\n_(The AI didn't respond, so this is a built-in answer. Error: {type(e).__name__})_")


def close_bot():
    st.session_state.bot_open = False


@st.dialog("🤖 Chat bot for queries", width="large", on_dismiss=close_bot)
def chat_bot():
    if missing_key():
        st.caption("AI is off, so I'm using simple built-in answers. Add GROQ_API_KEY in Streamlit Secrets to turn it on.")
    messages = st.container(height=380)
    suggestion = None
    if not st.session_state.chat:
        st.caption("Try one of these:")
        cols = st.columns(2)
        for i, s in enumerate(["How much did I spend on food in October?", "Where did I spend the most?",
                               "How much did I save each month?", "Is my account number safe?"]):
            if cols[i % 2].button(s, use_container_width=True, key=f"sug{i}"):
                suggestion = s
    with st.form("bot_form", clear_on_submit=True, border=False):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        typed = c1.text_input("Your question", placeholder="Ask about your spending or the app...",
                              label_visibility="collapsed")
        sent = c2.form_submit_button("Send", type="primary", use_container_width=True)
    question = (typed if sent else "") or suggestion
    if question:
        with st.spinner("Thinking..."):
            reply = get_reply(question)
        st.session_state.chat += [{"role": "user", "content": question}, {"role": "assistant", "content": reply}]
        if suggestion:
            st.rerun(scope="fragment")  # hide the suggestions
    with messages:
        if not st.session_state.chat:
            st.chat_message("assistant").write(f"Hi {profile['first_name']}! Ask me about your spending, "
                                               "or about privacy, uploads and your account.")
        for m in st.session_state.chat:
            st.chat_message(m["role"]).write(m["content"])


# ---------- settings ----------
GENDERS = ["Prefer not to say", "Female", "Male"]


def when(timestamp):
    """Upload time in the user's own time zone, like '22 Dec 2026, 6:44 AM'."""
    try:
        zone = ZoneInfo(st.context.timezone or "UTC")
    except Exception:
        zone = ZoneInfo("UTC")
    return datetime.datetime.fromtimestamp(timestamp, zone).strftime("%d %b %Y, %I:%M %p").replace(", 0", ", ")


def statements_history():
    history = auth.statement_history(user)
    if not history:
        st.info("No statements yet. Each statement you upload is saved here, in a folder for its bank.")
        return
    st.caption("A folder is made for each bank the first time you upload one of its statements.")
    for b, (bank_name, items) in enumerate(history.items()):
        with st.expander(f"📁 {bank_name}  ({len(items)} statement{'s' if len(items) > 1 else ''})"):
            if st.button(f"Delete {bank_name} from history", key=f"delbank{b}", icon="🗑️"):
                auth.delete_bank(user, bank_name)
                st.rerun()
            for i, item in enumerate(items):
                showing = item["path"] == auth.statement_path(user)
                c1, c2, c3 = st.columns([3, 1, 1.4], vertical_alignment="center")
                c1.markdown(f"📄 **{html.escape(item['name'])}**" + ("  (showing now)" if showing else "")
                            + f"<br><small>Uploaded {when(item['uploaded'])}</small>", unsafe_allow_html=True)
                if c2.button("View", key=f"view{b}-{i}", disabled=showing):
                    auth.open_statement(user, item["path"])
                    st.session_state.chat, st.session_state.history = [], []
                    st.rerun()
                if c3.button("Delete from history", key=f"del{b}-{i}"):
                    auth.delete_from_history(user, item["path"])
                    st.rerun()


def menu(name, choices):
    """A small menu inside a dialog: shows the choices one under the other; clicking one opens
    just that section, with a Back button. Returns the open section, or None on the menu."""
    ss, key = st.session_state, f"{name}_page"
    if ss.get(key) is None:
        for choice in choices:
            if st.button(choice, key=f"{name}-{choice}", use_container_width=True):
                ss[key] = choice
                st.rerun(scope="fragment")
        return None
    if st.button("← Back", key=f"{name}-back", type="tertiary"):
        ss[key] = None
        st.rerun(scope="fragment")
    st.markdown(f"##### {ss[key]}")
    return ss[key]


@st.dialog("⚙️ Settings", width="medium")
def settings():
    page = menu("settings", ["📁 Statements history", "💰 Money settings"])
    if page and page.endswith("Statements history"):
        statements_history()
    elif page:
        money_settings()


def money_settings():
    with st.form("settings_form", border=False):
        cur_list = list(currency.CURRENCIES)
        stmt_cur = st.selectbox("My bank statement is in (used when the statement doesn't say)", cur_list,
                                index=cur_list.index(statement_cur))
        budget = st.number_input(f"Monthly budget ({stmt_cur})", min_value=0, step=100,
                                 value=int(float(profile["monthly_budget"] or 0)))
        if st.form_submit_button("Save", type="primary", use_container_width=True):
            auth.update_profile(user, monthly_budget=budget, statement_currency=stmt_cur)
            st.rerun()


@st.dialog("👤 My profile", width="large")
def my_profile():
    """Opened by clicking your name at the top left. These details stay on this server and are
    never sent to the AI."""
    c1, c2 = st.columns([1, 3], vertical_alignment="center")
    c1.markdown(f"<img src='{avatar_src}' style='width:110px;height:110px;border-radius:50%;border:2px solid #ddd'>",
                unsafe_allow_html=True)
    with c2:
        photo = st.file_uploader("Edit profile photo", type=["jpg", "jpeg", "png", "webp"])
        p1, p2 = st.columns(2)
        if p1.button("Save photo", disabled=photo is None, use_container_width=True):
            if error := auth.save_photo(user, photo.getvalue()):
                st.error(error)
            else:
                st.rerun()
        if p2.button("Remove profile photo", disabled=not auth.photo_path(user), use_container_width=True):
            auth.remove_photo(user)
            st.rerun()

    with st.container():  # plain boxes, so the State list can follow the Country you pick
        st.markdown("**Name**")
        n1, n2, n3 = st.columns(3)
        first = n1.text_input("First name", profile["first_name"])
        middle = n2.text_input("Middle name (optional)", profile["middle_name"])
        last = n3.text_input("Last name", profile["last_name"])
        gender = st.selectbox("Gender (picks the cartoon picture when you have no photo)", GENDERS,
                              index=GENDERS.index(profile["gender"]) if profile["gender"] in GENDERS else 0)
        st.markdown("**Address**")
        street = st.text_input("Street address", profile["street"])
        a1, a2 = st.columns(2)
        building = a1.text_input("Building / Apt", profile["building"])
        city = a2.text_input("City (also used to find shops on the map)", profile["city"])
        a3, a4, a5 = st.columns(3)
        country_list = list(places.countries())
        country = a3.selectbox("Country", country_list, placeholder="Select…",
                               index=country_list.index(profile["country"]) if profile["country"] in country_list
                               else None) or ""
        state_list = places.states(country)
        if state_list:
            state = a4.selectbox("State / province", state_list, placeholder="Select…",
                                 index=state_list.index(profile["state"]) if profile["state"] in state_list
                                 else None) or ""
        else:  # a country without states, or none picked yet
            state = a4.text_input("State / province", profile["state"], disabled=not country,
                                  placeholder="Pick a country first" if not country else "")
        zipcode = a5.text_input("ZIP / postal code", profile["zipcode"])
        st.markdown("**Email** (you log in with it)")
        e1, e2 = st.columns(2)
        email = e1.text_input("Email", user)
        password = e2.text_input("Current password (only needed to change your email)", type="password")
        if st.button("Save profile", type="primary", use_container_width=True):
            if zipcode.strip() and not re.fullmatch(r"[A-Za-z0-9 -]{3,10}", zipcode.strip()):
                st.error("That ZIP code doesn't look right.")
                st.stop()
            if error := auth.update_profile(user, first_name=first, middle_name=middle, last_name=last,
                                            gender=gender, street=street, building=building, city=city,
                                            state=state, zipcode=zipcode, country=country):
                st.error(error)
                st.stop()
            if email.strip().lower() != user:
                if error := auth.change_email(user, email, password):
                    st.error(error)
                    st.stop()
                st.session_state.user = email.strip().lower()
            st.rerun()


HOW_IT_WORKS = """
digraph {
  rankdir=TB; bgcolor="transparent"; nodesep=0.3; ranksep=0.25;
  node [shape=box style="rounded,filled" fillcolor="#eef4fd" color="#257de0" fontname="Helvetica" fontsize=12
        width=3.0 height=0.45 fixedsize=true];
  edge [color="#8c8c8c" arrowsize=0.7];
  a [label="1. Log in"];
  b [label="2. Upload your bank statement"];
  c [label="3. Pick a date, month or year"];
  d [label="4. See your money: graphs and table"];
  e [label="5. Ask the chat bot a question"];
  a -> b -> c -> d -> e;
}
"""

# what each picture on the dashboard shows, and why it's there (shown under About -> How to use?)
GRAPH_GUIDE = [
    ("Money In, Money Out, Saved", None,
     "Three big numbers at the top: what came into your account, what went out, and the difference. "
     "We start with them because they answer the first question everyone has: am I spending less than I earn?"),
    ("Where your money went (ring chart)", "category_donut",
     "Each slice is a kind of spending, like Rent or Food, sized by how much of your money it took. "
     "A ring makes it easy to see the biggest slice at a glance, and the total sits in the middle."),
    ("Top places you spent (bars)", "top_merchants",
     "The shops and people you paid the most, longest bar first. "
     "Bars are the easiest way to compare amounts side by side, so you can spot where to cut back."),
    ("Money in vs money out, by month (paired bars)", "income_vs_spending",
     "For each month, a bar for money in next to a bar for money out. "
     "Putting the pair together shows straight away which months you saved and which you overspent."),
    ("Spending through the month (lines)", "spending_pace",
     "A running total of your spending from day 1 to the end of the month, one line per month. "
     "A steep part means a lot of spending in a few days, and comparing lines shows if this month is ahead of last."),
    ("Which days you spend the most (bars)", "by_weekday",
     "How much you spent on each day of the week. "
     "It shows habits, like spending more at weekends, that a list of payments hides."),
    ("Transactions table", None,
     "Every payment with its date, ID, shop, category, how you paid and where. "
     "It's the detail behind the graphs, so you can check any number. In-person payments get a 'View on map' link."),
]


def graph_guide():
    example, _ = finance.load_statement("sample_statement.csv")  # made-up data, just for the small pictures
    for title, chart, text in GRAPH_GUIDE:
        pic, words = st.columns([1, 1.4], vertical_alignment="center")
        if chart:
            fig = getattr(charts, chart)(example)
            fig.update_layout(height=170, showlegend=False, margin=dict(l=0, r=0, t=0, b=0))
            fig.update_traces(selector=dict(type="pie"), textinfo="none")
            fig.update_xaxes(visible=False)
            fig.update_yaxes(visible=False)
            fig.update_layout(annotations=[])
            pic.plotly_chart(fig, use_container_width=True, config={"staticPlot": True}, key=f"guide-{chart}")
        else:
            pic.markdown("<div style='font-size:42px;text-align:center'>"
                         + ("💰" if title.startswith("Money In") else "📋") + "</div>", unsafe_allow_html=True)
        words.markdown(f"**{title}**  \n{text}")
        if title != GRAPH_GUIDE[-1][0]:
            st.divider()


POLICY = """
**What this app keeps** (on the app's server, in a folder only your account can open)
- Your account: name, email and password. The password is stored only as a scrambled hash, never as text.
- Your profile details and photo, if you add them.
- A tidy copy of each statement you upload: the bank's name, your name and the transactions.
  Your account number, address and the rest of the statement's top part are thrown away.
- Cash expenses you add by hand.

**Storage is temporary.** This app runs on free hosting, which can wipe saved data when the app restarts.
Don't use it as your only copy of anything.

**What the AI chat bot gets**
- Your question, with names, account and card numbers, emails and phone numbers hidden first.
- Small summaries it asks for, like totals per category, shop names, and dates and amounts in one category.
- Never your full statement, account number, address, profile, or what you typed for cash expenses.
- The AI runs at an outside AI service (set by the app owner), which handles it under its own terms.

**Rules**
- Upload only your own statements.
- The chat bot won't share account or personal details, data of other users, or help with hacking.
- Password reset links work once, for 30 minutes.
- Numbers here are estimates from your statement. Your bank's statement is the official record.
  This app is not financial advice.

**Your choices**
- Delete any statement, cash expense or your photo at any time (Settings, the cash list, or your profile).
- Deleting your whole account isn't available in the app yet.
"""


@st.dialog("ℹ️ About", width="medium")
def about():
    page = menu("about", ["❓ How to use?", "📜 Policy & rules"])
    if page is None:
        st.caption("A simple app to see where your money goes, from your own bank statement.")
        if st.button("▶️ Take the tour again", type="tertiary"):
            st.session_state.tour_step = 0
            st.rerun()  # closes this window and starts the tour
    elif page.endswith("How to use?"):
        st.markdown("**The steps**")
        st.graphviz_chart(HOW_IT_WORKS, use_container_width=False)
        st.markdown("**What each picture on your dashboard means**")
        graph_guide()
    else:
        st.markdown(POLICY)


# ---------- top bar: avatar + name on the left, settings + logout on the right ----------
# your photo if you added one, otherwise the cartoon for your gender
if auth.photo_path(user):
    with open(auth.photo_path(user), "rb") as f:
        avatar_src = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
else:
    avatar_src = "data:image/svg+xml;base64," + base64.b64encode(avatars.for_gender(profile["gender"]).encode()).decode()
robot = base64.b64encode(avatars.ROBOT.encode()).decode()
st.markdown(f"""<style>
.topbar {{display:flex; align-items:center; gap:12px}}
.topbar img {{width:56px; height:56px; border-radius:50%; border:2px solid #ddd}}
.topbar b {{font-size:1.3rem}}
.st-key-profile_button button p {{font-size:1.3rem; font-weight:700}}
.st-key-profile_button button:hover p {{text-decoration:underline}}
.st-key-robot {{position:fixed; bottom:24px; right:24px; z-index:1000; width:auto !important}}
.st-key-robot button {{width:72px; height:72px; border-radius:50%; font-size:0; border:2px solid #4c8bf5;
  background:#fff url("data:image/svg+xml;base64,{robot}") center/75% no-repeat; box-shadow:0 4px 14px #0004}}
.st-key-robot button p {{display:none}}
.st-key-robot::before {{content:"Chat bot for queries"; position:absolute; right:80px; bottom:22px; white-space:nowrap;
  background:#4c8bf5; color:#fff; padding:4px 10px; border-radius:12px; font-size:0.85rem}}
</style>""", unsafe_allow_html=True)

left, right = st.columns([3, 2], vertical_alignment="center")
with left:
    pic, name_col = st.columns([1, 10], vertical_alignment="center")
    pic.markdown(f"<div class='topbar'><img src='{avatar_src}' alt='profile picture'></div>", unsafe_allow_html=True)
    full_name = " ".join(x for x in (profile["first_name"], profile["middle_name"], profile["last_name"]) if x)
    if name_col.button(full_name, key="profile_button", type="tertiary", help="Click to edit your profile"):
        my_profile()
with right:
    _, b0, b1, b2 = st.columns([3, 1.3, 0.7, 0.7], vertical_alignment="center")
    if b0.button("About", icon=":material/info:", key="about_button", use_container_width=True):
        st.session_state.about_page = None
        about()
    if b1.button("", icon=":material/settings:", help="Settings", key="settings_icon", use_container_width=True):
        st.session_state.settings_page = None
        settings()
    if b2.button("", icon=":material/logout:", help="Log out", key="logout_icon", use_container_width=True):
        st.session_state.clear()
        st.rerun()
st.divider()

# ---------- dashboard ----------
st.subheader(f"Welcome back, {profile['first_name']} 👋")

# upload file + Send
HELP = ("If it still doesn't work, tell us your bank's name and the column names at the top of the "
        "transactions table (for example: Txn Date, Narration, Withdrawal Amt, Deposit Amt, Balance). "
        "Please don't share the statement itself.")
c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
uploaded = c1.file_uploader("Upload your bank statement (PDF or CSV)", type=["pdf", "csv"])
if st.session_state.get("needs_pdf_password"):
    st.text_input("This PDF is locked. Enter its password (it is not saved anywhere)", type="password", key="pdf_password")
    st.caption("Banks often use something like the first 4 letters of your name + your date of birth. "
               "Check the email the statement came with.")
if c2.button("Send", type="primary", use_container_width=True, disabled=uploaded is None):
    try:
        rows, header = reader.read_statement(uploaded.getvalue(), uploaded.name, st.session_state.get("pdf_password", ""),
                                             ask_columns=None if missing_key() else guess_columns)
    except reader.NeedsPassword:
        if st.session_state.get("pdf_password"):
            st.error("That password didn't open the PDF. Please try again.")
        st.session_state.needs_pdf_password = True
        if not st.session_state.get("pdf_password"):
            st.rerun()
    except reader.StatementError as e:
        st.error(f"Sorry, I couldn't read **{uploaded.name}**. {e}")
        st.caption(HELP)
    except Exception:
        st.error(f"Sorry, I couldn't read **{uploaded.name}**. Its layout is new to me.")
        st.caption(HELP)
    else:
        # keep only a tidy copy: bank, name (to hide it from the AI) and transactions. No account number.
        bank = finance.find_bank(header)
        # the name is only kept so it can be hidden from the AI. If the statement doesn't label it, use the account's name.
        holder = finance.find_name(header) or f"{profile['first_name']} {profile['last_name']}"
        tidy = reader.to_simple_csv(rows, bank, holder, finance.find_currency(header, bank))
        # saved in this user's own folder, in a folder for this bank (Settings → Statements history)
        auth.save_statement(user, "statement.csv", tidy.encode(), bank or "Other bank", uploaded.name)
        st.session_state.uploaded_name = uploaded.name
        st.session_state.needs_pdf_password = False
        st.session_state.pop("pdf_password", None)
        st.session_state.chat, st.session_state.history = [], []
        st.rerun()

if not txns:
    st.error("Sorry, I couldn't read your saved statement. Please delete it and upload it again.")
    if st.button("Delete my statement"):
        auth.delete_statement(user)
        st.rerun()
    st.stop()
shown = next((i for items in auth.statement_history(user).values() for i in items if i["path"] == path), None)
name = shown["name"] if shown else "the fake sample statement"
st.success(f"Using **{name}**: {len(txns)} transactions, {txns[0]['date']} to {txns[-1]['date']}.")
st.markdown((f"🏦 This statement belongs to **{bank}**." if bank else "🏦 Couldn't tell which bank this statement is from.")
            + f" Amounts are in **{statement_cur}**.")
if auth.statement_path(user) and st.button("Delete my statement"):
    auth.delete_statement(user)
    st.session_state.pop("uploaded_name", None)
    st.session_state.chat, st.session_state.history = [], []
    st.rerun()

# how do you want to check + currency
def cash_form(entry=None):
    """The add / edit form for cash spent by hand. New entries start blank ("Select…").
    * = must be filled in. Plain boxes, not a form, so there is no "Press Enter" hint."""
    e = entry or {}
    cur_list, paid_list = list(currency.CURRENCIES), ["Cash", "Gift card", "Other"]
    when_spent = st.date_input("📅 Date *", datetime.date.fromisoformat(e["date"]) if e else None,
                               min_value=datetime.date(1950, 1, 1), max_value=datetime.date.today(),
                               format="DD/MM/YYYY")
    c1, c2 = st.columns([2, 1])
    amount = c1.number_input("Amount spent *", min_value=0.0, step=1.0, format="%.2f",
                             value=e.get("amount"), placeholder="0.00")
    cash_cur = c2.selectbox("Currency *", cur_list, placeholder="Select…",
                            index=cur_list.index(e["currency"]) if e.get("currency") in cur_list else None)
    c3, c4 = st.columns(2)
    paid_with = c3.selectbox("Paid with", paid_list, placeholder="Select…",
                             index=paid_list.index(e["paid_with"]) if e.get("paid_with") in paid_list else None)
    category = c4.selectbox("Category", finance.CASH_CATEGORIES, placeholder="Select…",
                            index=finance.CASH_CATEGORIES.index(e["category"])
                            if e.get("category") in finance.CASH_CATEGORIES else None)
    spent_on = st.text_input("Spent on (optional)", "" if e.get("spent_on") in (None, "Cash spending") else e["spent_on"],
                             placeholder="e.g. vegetables at the market, haircut, bus ticket")
    location = st.text_input("Location (optional)", e.get("location", ""), placeholder="e.g. Farmers Market, Denton TX")
    st.caption("This is added to your Money Out and the graphs. A different currency is converted to your "
               "statement's currency.")
    if st.button("Save", type="primary", use_container_width=True):
        if not when_spent:
            st.error("Please pick the date.")
            return
        if not amount:
            st.error("Please enter the amount spent.")
            return
        if not cash_cur:
            st.error("Please pick the currency.")
            return
        details = (when_spent.isoformat(), amount, spent_on, category, paid_with, location, cash_cur)
        error = auth.update_cash(user, e["id"], *details) if entry else auth.add_cash(user, *details)
        if error:
            st.error(error)
        else:
            st.rerun()


@st.dialog("➕ Add cash expense")
def add_cash_dialog():
    """For money spent by hand (cash), which the bank statement can't show."""
    cash_form()


@st.dialog("✏️ Edit cash expense")
def edit_cash_dialog(entry):
    cash_form(entry)


st.markdown("#### How do you want to check?")
left, right = st.columns([3, 1])
with left:
    dates = [datetime.date.fromisoformat(t["date"]) for t in txns]
    latest = max(dates)
    # every year from 1950 to now
    this_year = datetime.date.today().year
    year_choices = list(range(this_year, 1949, -1))
    first_day, today = datetime.date(1950, 1, 1), datetime.date.today()
    ss = st.session_state
    if ss.get("for_statement") != path:  # a new statement: start at its latest month
        ss.for_statement, ss.pick_date, ss.pick_range = path, latest, (latest.replace(day=1), latest)
        ss.pick_month, ss.pick_year, ss.pick_weekday = finance.MONTH_NAMES[latest.month - 1], latest.year, "Wednesday"

    mode = st.segmented_control("Show by", ["Date", "Weekday", "Month", "Year", "Date range", "Up to a date"],
                                default="Month", key="period_mode", label_visibility="collapsed") or "Month"
    # the date boxes open a small calendar (with month and year dropdowns) when clicked
    if mode == "Date":
        c1, _ = st.columns([1, 2])
        value = c1.date_input("📅 Pick a date", key="pick_date", min_value=first_day, max_value=today,
                              format="DD/MM/YYYY")
        label = f"{value:%a %d %b %Y}"
    elif mode == "Weekday":
        w1, w2, w3 = st.columns(3)
        weekday = w1.selectbox("Day of the week", finance.WEEKDAYS, key="pick_weekday")
        month = w2.selectbox("Month", finance.MONTH_NAMES, key="pick_month")
        year = w3.selectbox("Year", year_choices, key="pick_year")
        value, label = (weekday, month, year), f"every {weekday} in {month} {year}"
    elif mode == "Month":
        m1, m2 = st.columns(2)
        month = m1.selectbox("Month", finance.MONTH_NAMES, key="pick_month")
        year = m2.selectbox("Year", year_choices, key="pick_year")
        value, label = (month, year), f"{month} {year}"
    elif mode == "Year":
        value = st.selectbox("Year", [str(y) for y in year_choices], index=year_choices.index(latest.year))
        label = value
    elif mode == "Date range":
        c1, _ = st.columns([1, 2])
        picked_range = c1.date_input("📅 From – to (click two dates)", key="pick_range",
                                     min_value=first_day, max_value=today, format="DD/MM/YYYY")
        value = tuple(picked_range) if len(picked_range) == 2 else (picked_range[0], picked_range[0])
        label = f"{value[0]:%d %b %Y} to {value[1]:%d %b %Y}"
    else:
        c1, _ = st.columns([1, 2])
        value = c1.date_input("📅 Up to", today, min_value=first_day, max_value=today, format="DD/MM/YYYY")
        label = f"up to {value:%d %b %Y}"
with right:
    cur_list = list(currency.CURRENCIES)
    show_cur = st.selectbox("Currency", cur_list, index=cur_list.index(statement_cur))

rate, live = currency.get_rate(statement_cur, show_cur)
sym = currency.CURRENCIES[show_cur]
if show_cur != statement_cur:
    st.caption(f"1 {statement_cur} = {rate:.4f} {show_cur} " + ("(live rate)" if live else "(approximate rate)"))



picked = finance.filter_period(txns, mode, value)
converted = [dict(t, amount=t["amount"] * rate) for t in picked]
all_converted = [dict(t, amount=t["amount"] * rate) for t in txns]

income = sum(t["amount"] for t in converted if t["type"] == "credit")
spent = sum(t["amount"] for t in converted if t["type"] == "debit")
c1, c2, c3 = st.columns(3)
c1.metric(f"Money In ({label})", currency.fmt(income, show_cur))
c2.metric("Money Out", currency.fmt(spent, show_cur))
c3.metric("Saved", currency.fmt(income - spent, show_cur))

budget = float(profile["monthly_budget"] or 0) * rate
if budget and mode == "Month":
    st.write(f"**Budget for {label}:** {currency.fmt(spent, show_cur)} of {currency.fmt(budget, show_cur)}")
    st.progress(min(spent / budget, 1.0))
    if spent > budget:
        st.warning("You went over your monthly budget.")

# ---------- graphs (only for the period you picked, and only if there is something to show) ----------
spending = [t for t in converted if t["type"] == "debit"]
days_with_data = {t["date"] for t in converted}
if not converted:
    st.info(f"No money in or out on {label}, so there is nothing to plot. Try another date or period.")
else:
    if spending:
        left, right = st.columns(2)
        with left:
            st.markdown(f"**Where your money went** ({label})")
            st.plotly_chart(charts.category_donut(converted, sym), use_container_width=True)
        with right:
            st.markdown(f"**Top places you spent** ({label})")
            st.plotly_chart(charts.top_merchants(converted, sym=sym), use_container_width=True)
    else:
        st.info(f"No spending on {label}, only money coming in.")
    if len(days_with_data) > 1:  # these graphs need more than one day to say anything
        left, right = st.columns(2)
        with left:
            st.markdown(f"**Money in vs money out, by month** ({label})")
            st.plotly_chart(charts.income_vs_spending(converted, sym), use_container_width=True)
        if spending:
            with right:
                st.markdown(f"**Spending through the month** ({label})")
                st.plotly_chart(charts.spending_pace(converted, sym), use_container_width=True)
            if mode not in ("Date", "Weekday", "Day"):
                st.markdown(f"**Which days you spend the most** ({label})")
                st.plotly_chart(charts.by_weekday(converted, sym), use_container_width=True)

# ---------- transactions table (at the bottom) ----------
st.markdown(f"#### Transactions ({label})")
st.caption("The map is only for in-person payments at shops and ATMs. For payments to people you see "
           "who it was, never where they live.")


def table_row(t):
    place, link = finance.where(t, profile.get("city") or "")
    return {"Date": t["date"], "Transaction ID": t["id"], "Merchant": t.get("person") or t["merchant"],
            "Category": t["category"], "Payment mode": t["mode"], "Amount": t["amount"],
            "Type": "Money in" if t["type"] == "credit" else "Money out",
            "Location": place, "Map": link or ""}


if converted:
    table = pd.DataFrame([table_row(t) for t in converted])
    # fixed widths (in pixels) so the whole table fits on a laptop screen. On a smaller screen it
    # scrolls sideways. The Map link comes before Location, so it's always visible.
    st.caption("↔ On a small screen, scroll sideways in the table (or click ⛶ at its top right for full screen).")
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_order=["Date", "Transaction ID", "Merchant", "Category", "Payment mode", "Amount", "Type",
                               "Map", "Location"],
                 column_config={
        "Date": st.column_config.TextColumn("Date", width=95),
        "Transaction ID": st.column_config.TextColumn("Transaction ID", width=125),
        "Merchant": st.column_config.TextColumn("Merchant", width=150),
        "Category": st.column_config.TextColumn("Category", width=105),
        "Payment mode": st.column_config.TextColumn("Payment mode", width=105),
        "Amount": st.column_config.NumberColumn(f"Amount ({show_cur})", format="%.2f", width=110),
        "Type": st.column_config.TextColumn("Type", width=90),
        "Map": st.column_config.LinkColumn("Map", display_text="📍 View on map", width=125),
        "Location": st.column_config.TextColumn("Location", width=300),
    })
else:
    st.write("No transactions.")

# ---------- cash spent by hand: list with delete ----------
entries = auth.cash_entries(user)
st.markdown("#### 🖐️ Cash spent by hand")
a1, _ = st.columns([1, 3])
if a1.button("➕ Add cash expense", key="add_cash", use_container_width=True, help="Spent cash by hand? Add it here"):
    add_cash_dialog()
if not entries:
    st.caption("Nothing yet. Use ➕ Add cash expense above for money you spent in cash.")
else:
    for e in sorted(entries, key=lambda e: e["date"], reverse=True):
        c1, c2, c3, c4, c5, c6 = st.columns([1.2, 3, 1.4, 1.2, 0.9, 0.9], vertical_alignment="center")
        c1.write(datetime.date.fromisoformat(e["date"]).strftime("%d %b %Y"))
        c2.write(f"**{e['spent_on']}**" + (f"  ·  📍 {e['location']}" if e.get("location") else ""))
        c3.write(f"{e['category']} · {e.get('paid_with', 'Cash')}")
        c4.write(currency.fmt(e["amount"], e.get("currency") or statement_cur))
        if c5.button("✏️ Edit", key=f"editcash-{e['id']}", use_container_width=True):
            edit_cash_dialog(e)
        if c6.button("🗑️ Delete", key=f"delcash-{e['id']}", use_container_width=True):
            auth.delete_cash(user, e["id"])
            st.rerun()
    if len(entries) > 1 and st.button("Delete all cash entries"):
        auth.delete_cash(user)
        st.rerun()

# look up one transaction by its ID
st.markdown("#### Find a transaction by ID")
c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
wanted = c1.text_input("Transaction ID", key="find_id", placeholder="e.g. " + (txns[2]["id"] if len(txns) > 2 else "TXN1234ABCD"))
c2.button("Find", use_container_width=True)
if wanted.strip():
    found = [t for t in all_converted if t["id"].lower() == wanted.strip().lower()]
    if not found:
        st.warning("No transaction with that ID in your statement.")
    for t in found:
        place, link = finance.where(t, profile.get("city") or "")
        with st.container(border=True):
            st.write(f"**{t['merchant']}** · {t['date']} · {currency.fmt(t['amount'], show_cur)} · "
                     f"{t['category']} · {t['mode']}")
            st.write(f"**Where:** {place}")
            if link:
                st.link_button("Open in Google Maps", link)
                if not t["location"]:
                    st.caption("Your statement doesn't say which branch, so this searches for the shop "
                               "near the city in your Settings.")

st.caption("Have a question? Click the robot at the bottom right.")

# ---------- the robot button ----------
with st.container(key="robot"):
    if st.button("Chat bot for queries", help="Chat bot for queries"):
        st.session_state.bot_open = True
if st.session_state.get("bot_open"):
    chat_bot()

# ---------- first-visit tour ----------
# (what to highlight on the page, title, words). The highlight is found with a CSS selector.
TOUR = [
    ("[data-testid=stAlert]", "👋 Welcome!",
     "Everything you see right now comes from a **fake bank statement** that we loaded for you, so you can "
     "look around safely. Now let me show you how the app works, step by step."),
    ("[data-testid=stFileUploader]", "1. Upload your statement",
     "Click **Upload**, pick your bank statement (PDF or CSV) and press **Send**. It works with any bank in any "
     "country. Your account number and address are thrown away."),
    (".st-key-period_mode", "2. Pick a period",
     "Choose how to look at your money: one date, a weekday, a month, a year, a date range or everything up to a date."),
    ("[data-testid=stHorizontalBlock]:has([data-testid=stMetric])", "3. Your totals",
     "**Money In**, **Money Out** and what you **Saved** in the period you picked."),
    ("[data-testid=stHorizontalBlock]:has([data-testid=stPlotlyChart])", "4. Graphs",
     "Where your money went, the top places you spent, and month by month. Point at a graph for details. "
     "About → How to use? explains each one."),
    ("[data-testid=stDataFrame]", "5. Every transaction",
     "Each payment with its date, ID, shop, category and how you paid. In-person payments get a 'View on map' link."),
    (".st-key-add_cash", "6. Cash spent by hand",
     "Spent cash the bank can't see? Add it here. It's added to your Money Out and the graphs, and you can "
     "edit or delete it any time."),
    (".st-key-find_id", "7. Find a transaction",
     "Type a transaction ID to see its details and where it happened."),
    (".st-key-robot", "8. Chat bot",
     "Ask questions like *How much did I spend on food?* It never shares account or personal details."),
    (".st-key-profile_button", "9. Your profile, Settings and About",
     "Click your name to edit your profile. The ⚙️ button has your statements history and money settings. "
     "**About** has the how-to guide, the rules, and this tour again."),
    ("", "🎉 You're ready to use the app!", "Happy saving !!"),
]


def end_tour():
    st.session_state.tour_step = None
    auth.update_profile(user, tour_done="yes")  # don't start it again for this account


if "tour_step" not in st.session_state:
    st.session_state.tour_step = None if profile.get("tour_done") == "yes" else 0
step = st.session_state.tour_step
if step is not None:
    spot, title, words = TOUR[step]
    st.markdown("""<style>
    .st-key-tour_card {position:fixed; left:24px; bottom:24px; width:390px; z-index:1000; background:white;
        border:1px solid #d6e4f5; border-radius:14px; padding:18px 20px; box-shadow:0 10px 30px rgba(0,0,0,.18);}
    .tour-spot {outline:3px solid #f59e0b !important; outline-offset:6px; border-radius:8px;
        box-shadow:0 0 0 9999px rgba(15,23,42,.25) !important; position:relative; z-index:999;}
    </style>""", unsafe_allow_html=True)
    with st.container(key="tour_card"):
        st.caption(f"Quick tour · {step + 1} of {len(TOUR)}")
        st.markdown(f"**{title}**")
        st.markdown(words)
        last = step == len(TOUR) - 1
        b1, b2, b3 = st.columns(3)
        if b1.button("Skip tour", key="tour_skip", type="tertiary", disabled=last):
            end_tour()
            st.rerun()
        if b2.button("Back", key="tour_back", disabled=step == 0, use_container_width=True):
            st.session_state.tour_step -= 1
            st.rerun()
        if b3.button("Finish" if last else "Next", key="tour_next", type="primary", use_container_width=True):
            if last:
                end_tour()
            else:
                st.session_state.tour_step += 1
            st.rerun()
    # highlight that part of the page and scroll to it (a tiny script; it only adds a CSS class)
    components.html(f"""<script>
    const doc = window.parent.document;
    doc.querySelectorAll('.tour-spot').forEach(e => e.classList.remove('tour-spot'));
    const sel = {spot!r};  // step {step}
    let tries = 0;
    const find = () => {{
        const el = sel && doc.querySelector(sel);
        if (el) {{ el.classList.add('tour-spot'); el.scrollIntoView({{behavior: 'smooth', block: 'center'}}); }}
        else if (sel && tries++ < 20) setTimeout(find, 150);
        else if (!sel) doc.querySelector('[data-testid=stMain]')?.scrollTo({{top: 0, behavior: 'smooth'}});
    }};
    find();
    </script>""", height=0)

# app.py
# The website. Run with: streamlit run app.py

import asyncio
import base64
import html
import os

import pandas as pd
import streamlit as st

import auth
import avatars
import charts
import finance
import help_bot
from agent import ask, build_agent, missing_key
from privacy import RESTRICTED_REPLY, is_restricted

st.set_page_config(page_title="Finance agent", page_icon="💸", layout="wide", initial_sidebar_state="collapsed")

# On Streamlit Cloud the key lives in Settings > Secrets. Copy it into the environment.
try:
    for name in ("LLM", "GROQ_API_KEY", "GOOGLE_API_KEY"):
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


if "user" not in st.session_state:
    st.markdown(
        "<h1 style='text-align:center'>Welcome to Our Finance Agent</h1>"
        "<p style='text-align:center;font-size:1.15rem'>We are here to help you calculate your daily expenses</p>",
        unsafe_allow_html=True,
    )
    if st.session_state.get("mismatch"):
        # red border on both password boxes
        st.markdown("<style>.st-key-su_pw [data-baseweb='input'], .st-key-su_pw2 [data-baseweb='input']"
                    "{border: 2px solid #e5484d !important}</style>", unsafe_allow_html=True)

    with st.container(border=True):
        login_tab, signup_tab = st.tabs(["Login", "Create Account"])
        with login_tab:
            with st.form("login"):
                email = st.text_input("Username", placeholder="Your email")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Login", type="primary", use_container_width=True):
                    first_name = auth.login(email, password)
                    if first_name:
                        st.session_state.user = email.strip().lower()
                        st.session_state.first_name = first_name
                        st.rerun()
                    else:
                        st.error("Wrong username or password")
        with signup_tab:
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
            elif st.session_state.get("su_done"):
                st.success("Account created! Go to the Login tab and use your email as the username.")
    st.stop()

user = st.session_state.user
profile = auth.get_profile(user)
if not profile:  # account no longer exists (e.g. the app was restarted on Streamlit Cloud)
    st.session_state.clear()
    st.rerun()
st.session_state.setdefault("chat", [])     # what's shown in the chat bot
st.session_state.setdefault("history", [])  # what the AI remembers

# ---------- statement ----------
path = auth.statement_path(user) or "sample_statement.pdf"
try:
    txns, holder = finance.load_statement(path)
except Exception:
    txns, holder = [], ""


# ---------- chat bot (opens from the robot button) ----------
def get_reply(question):
    if is_restricted(question):
        return RESTRICTED_REPLY
    if missing_key() or not txns:
        return help_bot.simple_answer(question, txns)
    async def run():
        agent = await build_agent(path)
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


@st.dialog("⚙️ Settings")
def settings():
    with st.form("settings_form", border=False):
        c1, c2 = st.columns(2)
        first = c1.text_input("First name", profile["first_name"])
        last = c2.text_input("Last name", profile["last_name"])
        gender = st.selectbox("Gender (sets your profile picture)", GENDERS,
                              index=GENDERS.index(profile["gender"]) if profile["gender"] in GENDERS else 0)
        city = st.text_input("City", profile["city"])
        budget = st.number_input("Monthly budget", min_value=0, step=1000,
                                 value=int(float(profile["monthly_budget"] or 0)))
        if st.form_submit_button("Save", type="primary", use_container_width=True):
            error = auth.update_profile(user, first_name=first, last_name=last, gender=gender,
                                        city=city, monthly_budget=budget)
            if error:
                st.error(error)
            else:
                st.rerun()


# ---------- top bar: avatar + name on the left, settings + logout on the right ----------
avatar = base64.b64encode(avatars.for_gender(profile["gender"]).encode()).decode()
robot = base64.b64encode(avatars.ROBOT.encode()).decode()
st.markdown(f"""<style>
.topbar {{display:flex; align-items:center; gap:12px}}
.topbar img {{width:56px; height:56px; border-radius:50%; border:2px solid #ddd}}
.topbar b {{font-size:1.3rem}}
.st-key-robot {{position:fixed; bottom:24px; right:24px; z-index:1000; width:auto !important}}
.st-key-robot button {{width:72px; height:72px; border-radius:50%; font-size:0; border:2px solid #4c8bf5;
  background:#fff url("data:image/svg+xml;base64,{robot}") center/75% no-repeat; box-shadow:0 4px 14px #0004}}
.st-key-robot button p {{display:none}}
.st-key-robot::before {{content:"Chat bot for queries"; position:absolute; right:80px; bottom:22px; white-space:nowrap;
  background:#4c8bf5; color:#fff; padding:4px 10px; border-radius:12px; font-size:0.85rem}}
</style>""", unsafe_allow_html=True)

left, right = st.columns([3, 2], vertical_alignment="center")
left.markdown(f"<div class='topbar'><img src='data:image/svg+xml;base64,{avatar}' alt='profile picture'>"
              f"<b>{html.escape(profile['first_name'] + ' ' + profile['last_name'])}</b></div>",
              unsafe_allow_html=True)
with right:
    b1, b2 = st.columns(2)
    if b1.button("⚙️ Settings", use_container_width=True):
        settings()
    if b2.button("Logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()
st.divider()

# ---------- dashboard ----------
st.subheader(f"Welcome back, {profile['first_name']} 👋")

uploaded = st.file_uploader("Upload your bank statement (PDF or CSV)", type=["pdf", "csv"])
if uploaded and st.session_state.get("uploaded_name") != uploaded.name:
    auth.save_statement(user, uploaded.name, uploaded.getvalue())  # saved in this user's own folder
    st.session_state.uploaded_name = uploaded.name
    st.session_state.chat, st.session_state.history = [], []
    st.rerun()

if not txns:
    st.error("Couldn't read that statement. The app expects a table with Date, Description, Debit and Credit columns.")
else:
    name = st.session_state.get("uploaded_name", "your statement") if auth.statement_path(user) else "the fake sample statement"
    st.success(f"Using **{name}**: {len(txns)} transactions, {txns[0]['date']} to {txns[-1]['date']}.")

if auth.statement_path(user) and st.button("Delete my statement"):
    auth.delete_statement(user)
    st.session_state.pop("uploaded_name", None)
    st.session_state.chat, st.session_state.history = [], []
    st.rerun()

if txns:
    income = sum(t["amount"] for t in txns if t["type"] == "credit")
    spent = sum(t["amount"] for t in txns if t["type"] == "debit")
    c1, c2, c3 = st.columns(3)
    c1.metric("Money in", finance.money(income))
    c2.metric("Money out", finance.money(spent))
    c3.metric("Saved", finance.money(income - spent))

    budget = float(profile["monthly_budget"] or 0)
    if budget:
        last_month = max(t["month"] for t in txns)
        used = sum(t["amount"] for t in txns if t["month"] == last_month and t["type"] == "debit")
        st.write(f"**Budget for {help_bot.pretty(last_month)}:** {finance.money(used)} of {finance.money(budget)}")
        st.progress(min(used / budget, 1.0))
        if used > budget:
            st.warning("You went over your monthly budget.")

    # ---------- graphs ----------
    months = sorted({t["month"] for t in txns})
    pick = st.segmented_control("Show", ["All months"] + [charts.month_label(m) for m in months],
                                default="All months")
    shown = [t for t in txns if pick in (None, "All months") or charts.month_label(t["month"]) == pick]

    left, right = st.columns(2)
    with left:
        st.markdown("**Where your money went**")
        st.plotly_chart(charts.category_donut(shown), use_container_width=True)
    with right:
        st.markdown("**Top places you spent**")
        st.plotly_chart(charts.top_merchants(shown), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.markdown("**Money in vs money out**")
        st.plotly_chart(charts.income_vs_spending(txns), use_container_width=True)
    with right:
        st.markdown("**Spending through the month**")
        st.plotly_chart(charts.spending_pace(txns), use_container_width=True)

    with st.expander("See all transactions"):
        table = pd.DataFrame(shown)[["date", "merchant", "category", "amount", "type"]]
        st.dataframe(table, hide_index=True, use_container_width=True)

st.caption("Have a question? Click the robot at the bottom right.")

# ---------- the robot button ----------
with st.container(key="robot"):
    if st.button("Chat bot for queries", help="Chat bot for queries"):
        st.session_state.bot_open = True
if st.session_state.get("bot_open"):
    chat_bot()

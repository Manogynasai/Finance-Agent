# app.py
# The website. Run with: streamlit run app.py

import asyncio
import os

import pandas as pd
import streamlit as st

import auth
import finance
import help_bot
from agent import ask, build_agent, missing_key
from privacy import RESTRICTED_REPLY, is_restricted

st.set_page_config(page_title="Finance agent", page_icon="💸", layout="centered")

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
st.session_state.setdefault("chat", [])     # what's shown on screen
st.session_state.setdefault("history", [])  # what the AI remembers

# ---------- sidebar ----------
with st.sidebar:
    st.write(f"Hi, **{st.session_state.first_name}**")
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()

# ---------- header + upload ----------
st.title("💸 Finance agent")

uploaded = st.file_uploader("Upload your bank statement (PDF or CSV)", type=["pdf", "csv"])
if uploaded and st.session_state.get("uploaded_name") != uploaded.name:
    auth.save_statement(user, uploaded.name, uploaded.getvalue())  # saved in this user's own folder
    st.session_state.uploaded_name = uploaded.name
    st.session_state.chat, st.session_state.history = [], []

path = auth.statement_path(user)
if path:
    with st.sidebar:
        if st.button("Delete my statement"):
            auth.delete_statement(user)
            st.session_state.pop("uploaded_name", None)
            st.session_state.chat, st.session_state.history = [], []
            st.rerun()
else:
    path = "sample_statement.pdf"

try:
    txns, holder = finance.load_statement(path)
except Exception:
    st.error("Couldn't read that statement. The app expects a table with Date, Description, Debit and Credit columns.")
    st.stop()

if txns:
    name = st.session_state.get("uploaded_name", "the fake sample statement")
    st.success(f"Using **{name}**: {len(txns)} transactions, {txns[0]['date']} to {txns[-1]['date']}. Ask me anything below.")

# ---------- quick summary ----------
income = sum(t["amount"] for t in txns if t["type"] == "credit")
spent = sum(t["amount"] for t in txns if t["type"] == "debit")
c1, c2, c3 = st.columns(3)
c1.metric("Money in", finance.money(income))
c2.metric("Money out", finance.money(spent))
c3.metric("Saved", finance.money(income - spent))

with st.expander("📊 Spending by category"):
    df = pd.DataFrame([t for t in txns if t["type"] == "debit"])
    if not df.empty:
        st.bar_chart(df.groupby("category")["amount"].sum().sort_values(ascending=False), horizontal=True)

# ---------- chat ----------
st.subheader("💬 Chat")
key = missing_key()
if key:
    st.info(f"AI is off ({key} isn't set), so I'll use simple built-in answers. "
            "To turn on the AI, add your key in Streamlit: Manage app > Settings > Secrets.")

for msg in st.session_state.chat:
    st.chat_message(msg["role"]).write(msg["content"])

# suggested questions, so people know what to ask
suggestion = None
if not st.session_state.chat:
    st.caption("Try one of these, or type your own question in the box at the bottom:")
    cols = st.columns(2)
    for i, s in enumerate(["How much did I spend on food in October?", "Where did I spend the most?",
                           "How much did I save each month?", "Is my account number safe?"]):
        if cols[i % 2].button(s, use_container_width=True):
            suggestion = s

question = st.chat_input("Ask about your spending or how the app works...") or suggestion
if question:
    st.chat_message("user").write(question)
    if is_restricted(question):
        reply = RESTRICTED_REPLY
    elif key:
        reply = help_bot.simple_answer(question, txns)
    else:
        with st.spinner("Thinking..."):
            async def run():
                agent = await build_agent(path)
                return await ask(agent, st.session_state.history, question, [holder])
            try:
                st.session_state.history = asyncio.run(run())
                reply = st.session_state.history[-1].text
            except Exception as e:
                reply = (help_bot.simple_answer(question, txns) +
                         f"\n\n_(The AI didn't respond, so this is a built-in answer. Error: {type(e).__name__})_")
    st.chat_message("assistant").write(reply)
    st.session_state.chat += [{"role": "user", "content": question}, {"role": "assistant", "content": reply}]

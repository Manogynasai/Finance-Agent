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
if "user" not in st.session_state:
    st.title("💸 Finance agent")
    st.write("Upload your bank statement and chat with it. Your account number and personal details stay private.")
    login_tab, signup_tab = st.tabs(["Log in", "Create account"])
    with login_tab:
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary"):
                if auth.login(username, password):
                    st.session_state.user = username.lower()
                    st.rerun()
                else:
                    st.error("Wrong username or password")
    with signup_tab:
        with st.form("signup"):
            username = st.text_input("Choose a username")
            password = st.text_input("Choose a password (8+ characters)", type="password")
            if st.form_submit_button("Create account", type="primary"):
                error = auth.create_account(username, password)
                if error:
                    st.error(error)
                else:
                    st.success("Account created. Go to 'Log in'.")
    st.stop()

user = st.session_state.user
st.session_state.setdefault("chat", [])     # what's shown on screen
st.session_state.setdefault("history", [])  # what the AI remembers

# ---------- sidebar ----------
with st.sidebar:
    st.write(f"Logged in as **{user}**")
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

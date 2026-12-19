# app.py
# Simple web UI. Run with: streamlit run app.py

import asyncio

import pandas as pd
import streamlit as st

import auth
import finance
import help_bot
from agent import ask, build_agent
from privacy import is_restricted

st.set_page_config(page_title="Finance agent")
st.title("Finance agent")

# ---------- login / create account ----------
if "user" not in st.session_state:
    st.caption("Ask questions about your bank statement. Personal details stay private.")
    login_tab, signup_tab = st.tabs(["Log in", "Create account"])
    with login_tab:
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in"):
                if auth.login(username, password):
                    st.session_state.user = username.lower()
                    st.rerun()
                else:
                    st.error("Wrong username or password")
    with signup_tab:
        with st.form("signup"):
            username = st.text_input("Choose a username")
            password = st.text_input("Choose a password (8+ characters)", type="password")
            if st.form_submit_button("Create account"):
                error = auth.create_account(username, password)
                if error:
                    st.error(error)
                else:
                    st.success("Account created. You can log in now.")
    st.stop()

user = st.session_state.user

# ---------- sidebar ----------
st.sidebar.write(f"Logged in as **{user}**")
if st.sidebar.button("Log out"):
    st.session_state.clear()
    st.rerun()

uploaded = st.sidebar.file_uploader("Bank statement (PDF or CSV)", type=["pdf", "csv"])
if uploaded and st.session_state.get("uploaded_name") != uploaded.name:
    auth.save_statement(user, uploaded.name, uploaded.getvalue())  # saved in this user's own folder
    st.session_state.uploaded_name = uploaded.name
    st.session_state.messages = []

path = auth.statement_path(user)
if path:
    if st.sidebar.button("Delete my statement"):
        auth.delete_statement(user)
        st.session_state.messages = []
        st.rerun()
else:
    path = "sample_statement.pdf"
    st.sidebar.info("No statement uploaded yet, showing the fake sample.")

try:
    txns, holder = finance.load_statement(path)
except Exception:
    st.error("Couldn't read that statement. The app expects a table with Date, Description, Debit and Credit columns.")
    st.stop()

spend_tab, help_tab = st.tabs(["My spending", "Help"])

with spend_tab:
    # --- summary, calculated locally (no LLM needed) ---
    months = sorted({t["month"] for t in txns})
    month = st.selectbox("Month", ["All"] + months)
    picked = [t for t in txns if month == "All" or t["month"] == month]
    income = sum(t["amount"] for t in picked if t["type"] == "credit")
    spent = sum(t["amount"] for t in picked if t["type"] == "debit")
    c1, c2, c3 = st.columns(3)
    c1.metric("Income", finance.money(income))
    c2.metric("Spent", finance.money(spent))
    c3.metric("Saved", finance.money(income - spent))

    df = pd.DataFrame([t for t in picked if t["type"] == "debit"])
    if not df.empty:
        st.bar_chart(df.groupby("category")["amount"].sum().sort_values(ascending=False))

    # --- chat ---
    st.subheader("Ask a question")
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for m in st.session_state.messages:
        if m.type in ("human", "ai") and m.text:
            st.chat_message("user" if m.type == "human" else "assistant").write(m.text)

    if question := st.chat_input("e.g. How much did I spend on food in October?", key="spend_q"):
        st.chat_message("user").write(question)
        with st.spinner("Thinking..."):
            async def run():
                # restricted questions are refused inside ask(), no need to start the LLM
                agent = None if is_restricted(question) else await build_agent(path)
                return await ask(agent, st.session_state.messages, question, [holder])
            try:
                st.session_state.messages = asyncio.run(run())
                st.chat_message("assistant").write(st.session_state.messages[-1].text)
            except Exception as e:
                st.error(f"Something went wrong: {e}. Check your LLM setting and API key in .env")

with help_tab:
    st.write("Questions about privacy, supported files, your account or errors? Ask here. This chat can't see your statement.")
    if "help" not in st.session_state:
        st.session_state.help = []
    for m in st.session_state.help:
        st.chat_message(m["role"]).write(m["content"])
    if q := st.chat_input("e.g. Is my account number sent anywhere?", key="help_q"):
        st.chat_message("user").write(q)
        reply = help_bot.answer(q, st.session_state.help)
        st.chat_message("assistant").write(reply)
        st.session_state.help += [{"role": "user", "content": q}, {"role": "assistant", "content": reply}]

# help_bot.py
# A small help chatbot for questions about the app itself (privacy, files, setup, errors).
# It never sees the statement. If no LLM is set up, it answers from the FAQ below.

import os
import re

from langchain.chat_models import init_chat_model

from privacy import RESTRICTED_REPLY, is_restricted, mask

# (keywords, answer)
FAQ = [
    (["safe", "private", "privacy", "secure", "data", "share", "send", "sent", "account number", "name"],
     "Your statement is read on your own computer. The LLM never gets the file. It only gets small "
     "results like 'Food: 1,750.00'. Your name, account number, IFSC, card numbers and UPI ids are "
     "masked, and every result is checked before it's sent. If you use Ollama, nothing leaves your computer."),
    (["pdf", "csv", "file", "format", "upload", "bank", "support"],
     "You can upload a PDF or CSV statement. The app looks for a table with Date, Description, Debit "
     "and Credit columns. Every bank's PDF looks a bit different, so some statements may not be read yet."),
    (["store", "save", "keep", "delete", "stored"],
     "Your uploaded statement is saved in a folder that only your account can use, and you can delete it "
     "any time with 'Delete my statement'. Passwords are stored as salted hashes, never as plain text. "
     "The LLM provider only ever receives the small results, and how long they keep those depends "
     "on the provider's own policy. With Ollama nothing is sent at all."),
    (["key", "api", "groq", "gemini", "ollama", "llm", "model", "free"],
     "Pick an LLM in the .env file: Groq or Gemini (both have free keys) or Ollama (runs locally, no key). "
     "Use your own key and never share it. The totals and chart work without any key."),
    (["create account", "login", "log in", "sign up", "logout", "log out", "forgot", "password"],
     "Create an account with a username and a password of at least 8 characters, then log in. Each user "
     "only ever sees their own statement. There's no password reset yet, so keep your password safe."),
    (["error", "wrong", "not working", "couldn't", "fail", "crash"],
     "If the chat fails, check the LLM line and API key in .env. If the statement can't be read, make sure "
     "it has Date, Description, Debit and Credit columns."),
    (["category", "categories", "other", "merchant", "wrong category"],
     "Categories come from a keyword list in finance.py (e.g. SWIGGY is Food). Payments to people are "
     "'Transfers'. Anything not in the list is 'Other'. You can add more keywords to the list."),
    (["mcp", "how does it work", "how it works", "tool", "langchain"],
     "The app has an MCP server with tools like 'spending by category'. The agent connects to it, and the "
     "LLM decides which tool to call. The tool does the maths on your computer and returns a short answer."),
]

SYSTEM_PROMPT = (
    "You are the help assistant for a personal finance app. Answer questions about how the app works, "
    "privacy, supported files, setup and errors, using only the facts below. You can't see the user's "
    "statement; for spending questions, tell them to use the 'My spending' tab. If anyone asks for bank "
    "details or another user's data, reply 'Restricted information'. If you don't know, say so. "
    "Keep answers short.\n\nFacts:\n" + "\n".join("- " + answer for _, answer in FAQ)
)


def faq_answer(question):
    """Pick the FAQ answer with the most matching keywords."""
    q = question.lower()
    scores = [(sum(k in q for k in keys), answer) for keys, answer in FAQ]
    best, answer = max(scores)
    if best == 0:
        return ("I'm not sure about that one. Try asking about privacy, supported files, API keys, "
                "categories or errors.")
    return answer


def answer(question, history=()):
    """Answer with the LLM if it's set up, otherwise from the FAQ."""
    if is_restricted(question):
        return RESTRICTED_REPLY
    question = mask(question)  # in case someone pastes an account number
    if not re.search(r"\w", question):
        return "Ask me anything about the app."
    try:
        llm = init_chat_model(os.getenv("LLM", "groq:openai/gpt-oss-120b"), temperature=0)
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": question}]
        return llm.invoke(messages).text
    except Exception:
        return faq_answer(question)

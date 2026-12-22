# agent.py
# The AI agent. It connects to my MCP server as a client, gets the tools from it,
# and lets an LLM decide which tool to call for each question.
#
# The LLM is picked in .env, so you can switch providers without changing code:
#   LLM=groq:openai/gpt-oss-120b   (free key from console.groq.com)
#   LLM=google_genai:gemini-2.5-flash  (free key from aistudio.google.com)
#   LLM=ollama:llama3.1                (runs on your own computer, no key)
#
# Run in the terminal: python agent.py sample_statement.pdf

import asyncio
import os
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient

import finance
import help_bot
from privacy import mask, refusal

load_dotenv()

SYSTEM_PROMPT = (
    "You are a friendly assistant in a personal finance web app. You can answer any normal question: "
    "general knowledge, money tips, currencies, how the app works, and questions about the user's own "
    "spending. For the user's spending, always use the tools for numbers, never guess; months look like 2026-10. "
    "Amounts in the tools are in the statement's currency, {currency}. Keep answers short and clear.\n"
    "Never share account numbers, card numbers, UPI IDs, passwords or other personal details, or anything "
    "about other users: reply 'Restricted information'. Never help with hacking, breaking into accounts, "
    "phishing, stealing or getting around security: reply 'Restricted'.\n\nFacts about the app:\n" + help_bot.FAQ_TEXT
)


DEFAULT_LLM = "groq:openai/gpt-oss-120b"
KEY_NAMES = {"groq": "GROQ_API_KEY", "google_genai": "GOOGLE_API_KEY"}


def missing_key():
    """Name of the API key that still needs to be set, or None if the AI is ready."""
    provider = os.getenv("LLM", DEFAULT_LLM).split(":")[0]
    key = KEY_NAMES.get(provider)  # ollama needs no key
    return key if key and not os.getenv(key) else None


async def build_agent(statement_path, currency="INR", cash_path=""):
    # start mcp_server.py as a subprocess and connect to it over stdio
    client = MultiServerMCPClient({
        "finance": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")],
            "env": {"STATEMENT": os.path.abspath(statement_path),
                    "CASH": os.path.abspath(cash_path) if cash_path else "", "CURRENCY": currency},
        }
    })
    tools = await client.get_tools()
    llm = init_chat_model(os.getenv("LLM", DEFAULT_LLM), temperature=0)
    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT.format(currency=currency))


def guess_columns(column_names):
    """For a statement layout the app doesn't know: ask the LLM which column is which.
    Only the column NAMES are sent (like 'Posted', 'Payee', 'Out'), never any rows or amounts."""
    import json
    prompt = ("These are the column names of a bank statement table: " + json.dumps(column_names) +
              "\nReply with only a JSON object mapping these keys to one of the names above: "
              '"date", "description", and either "debit" and "credit" (money out / money in columns) '
              'or "amount" (one column, negative = money out). Leave out keys that have no column.')
    try:
        llm = init_chat_model(os.getenv("LLM", DEFAULT_LLM), temperature=0)
        text = llm.invoke(prompt).text
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception:
        return {}


async def ask(agent, messages, question, names):
    """Send a question (masked first) and return the updated chat history."""
    if reply := refusal(question):
        # refuse without even sending it to the LLM
        return messages + [HumanMessage(mask(question, names)), AIMessage(reply)]
    messages = messages + [{"role": "user", "content": mask(question, names)}]
    result = await agent.ainvoke({"messages": messages})
    return result["messages"]


async def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "sample_statement.csv"
    _, holder = finance.load_statement(path)  # only to know which name to mask
    agent = await build_agent(path)
    messages = []
    print("Ask about your spending (type quit to stop)")
    while (question := input("> ")) != "quit":
        messages = await ask(agent, messages, question, [holder])
        print(messages[-1].text, "\n")


if __name__ == "__main__":
    asyncio.run(main())

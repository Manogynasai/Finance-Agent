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
from privacy import RESTRICTED_REPLY, is_restricted, mask

load_dotenv()

SYSTEM_PROMPT = (
    "You are the assistant in a personal finance web app. Answer questions about the user's spending "
    "using the tools (never guess numbers; months look like 2026-10), and answer questions about how the "
    "app works using the facts below. Keep answers short and friendly. Never share account numbers, card "
    "numbers, UPI IDs or personal details, or anything about other users; reply 'Restricted information'."
    "\n\nFacts about the app:\n" + help_bot.FAQ_TEXT
)


DEFAULT_LLM = "groq:openai/gpt-oss-120b"
KEY_NAMES = {"groq": "GROQ_API_KEY", "google_genai": "GOOGLE_API_KEY"}


def missing_key():
    """Name of the API key that still needs to be set, or None if the AI is ready."""
    provider = os.getenv("LLM", DEFAULT_LLM).split(":")[0]
    key = KEY_NAMES.get(provider)  # ollama needs no key
    return key if key and not os.getenv(key) else None


async def build_agent(statement_path):
    # start mcp_server.py as a subprocess and connect to it over stdio
    client = MultiServerMCPClient({
        "finance": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")],
            "env": {"STATEMENT": os.path.abspath(statement_path)},
        }
    })
    tools = await client.get_tools()
    llm = init_chat_model(os.getenv("LLM", DEFAULT_LLM), temperature=0)
    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)


async def ask(agent, messages, question, names):
    """Send a question (masked first) and return the updated chat history."""
    if is_restricted(question):
        # refuse without even sending it to the LLM
        return messages + [HumanMessage(mask(question, names)), AIMessage(RESTRICTED_REPLY)]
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

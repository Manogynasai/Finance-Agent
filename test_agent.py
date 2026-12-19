# Tests the agent + MCP server end to end, with a fake LLM (no API key needed).
import asyncio

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

import agent


class FakeLLM(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_agent_calls_mcp_tool(monkeypatch):
    replies = iter([
        AIMessage(content="", tool_calls=[{"name": "spending_by_category", "args": {"month": "2026-10"}, "id": "1"}]),
        AIMessage(content="You spent 1,750.00 on food."),
    ])
    monkeypatch.setattr(agent, "init_chat_model", lambda *a, **k: FakeLLM(messages=replies))

    async def run():
        a = await agent.build_agent("sample_statement.csv")
        return await agent.ask(a, [], "food in october? my account is 50100234567891", ["Asha Verma"])

    messages = asyncio.run(run())
    assert "[NUMBER]" in messages[0].text            # my question got masked
    assert "Food: 1,750.00" in messages[2].text      # tool result came from the MCP server
    assert messages[-1].text == "You spent 1,750.00 on food."

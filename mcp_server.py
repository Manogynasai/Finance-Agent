# mcp_server.py
# An MCP server that exposes my finance tools.
# Any MCP client can use it: my own app (agent.py / app.py), or tools like
# Claude Desktop, Cursor or VS Code.
# The statement path comes from the STATEMENT environment variable.

import os

from mcp.server.fastmcp import FastMCP

import finance
from privacy import check

txns, holder = finance.load_statement(os.environ.get("STATEMENT", "sample_statement.csv"))
# cash spent by hand (only category and amount, never what the user typed)
if os.environ.get("CASH") and os.path.exists(os.environ["CASH"]):
    import json
    with open(os.environ["CASH"]) as f:
        import currency
        entries = finance.cash_in_currency(json.load(f), os.environ.get("CURRENCY", "INR"), currency.get_rate)
        txns = finance.add_cash_spending(txns, entries, for_ai=True)
names = [holder]
mcp = FastMCP("my-finances")


# every result goes through check() so nothing personal leaves this server
@mcp.tool()
def spending_by_category(month: str = None) -> str:
    """Total spending per category. month looks like 2026-10 (optional)."""
    return check(finance.spending_by_category(txns, month), names)


@mcp.tool()
def top_merchants(n: int = 5, month: str = None) -> str:
    """Where I spent the most money. month looks like 2026-10 (optional)."""
    return check(finance.top_merchants(txns, n, month), names)


@mcp.tool()
def income_and_expenses(month: str = None) -> str:
    """Income, expenses and savings. month looks like 2026-10 (optional)."""
    return check(finance.income_and_expenses(txns, month), names)


@mcp.tool()
def list_transactions(category: str, month: str = None) -> str:
    """List transactions in a category like Food, Rent, Transfers. month optional."""
    return check(finance.list_transactions(txns, category, month), names)


@mcp.tool()
def list_months() -> str:
    """Which months the statement covers."""
    return ", ".join(sorted({t["month"] for t in txns}))


if __name__ == "__main__":
    mcp.run()  # stdio

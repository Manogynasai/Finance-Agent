# charts.py
# The dashboard graphs, made with Plotly. Each function takes the transactions
# and returns a figure that app.py shows with st.plotly_chart.

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# fixed colours, so a category always has the same colour in every chart and every month
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#8c8c8c"]
DONUT_COLORS = {"Rent": "#257de0", "Transfers": "#f47230", "Cash": "#00b894", "Groceries": "#f2a600",
                "Shopping": "#ee7fac", "Bills": "#008a17", "Food": "#6a4ce2", "Other": "#8c8c8c"}
MONEY_IN, MONEY_OUT = "#257de0", "#f47230"


def _style(fig, height=320):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0), hoverlabel=dict(font_size=13))
    return fig


def month_label(month):
    return pd.to_datetime(month + "-01").strftime("%b %Y")


def income_vs_spending(txns, sym=""):
    """Money in vs money out, side by side for each month."""
    df = pd.DataFrame(txns)
    table = df.pivot_table(index="month", columns="type", values="amount", aggfunc="sum").fillna(0)
    months = [month_label(m) for m in table.index]
    fig = go.Figure([
        go.Bar(name="Money in", x=months, y=table.get("credit", 0), marker_color=MONEY_IN,
               texttemplate="%{y:,.0f}", textposition="outside", hovertemplate="Money in: " + sym + "%{y:,.2f}<extra></extra>"),
        go.Bar(name="Money out", x=months, y=table.get("debit", 0), marker_color=MONEY_OUT,
               texttemplate="%{y:,.0f}", textposition="outside", hovertemplate="Money out: " + sym + "%{y:,.2f}<extra></extra>"),
    ])
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.05, yaxis_tickformat=",")
    return _style(fig)


def category_donut(txns, sym=""):
    """Share of spending per category. Small categories are folded into 'Other'."""
    df = pd.DataFrame([t for t in txns if t["type"] == "debit"])
    # categories without their own colour are counted as "Other"
    df["group"] = df["category"].where(df["category"].isin(DONUT_COLORS), "Other")
    totals = df.groupby("group")["amount"].sum()
    order = [c for c in DONUT_COLORS if c in totals.index]  # same order every time
    totals = totals[order]
    folded = sorted(set(df.loc[df["group"] == "Other", "category"]))
    # the legend says "Other"; hovering it shows which categories are inside
    names = [f"Other ({', '.join(folded)})" if c == "Other" and folded else c for c in totals.index]
    fig = go.Figure(go.Pie(labels=totals.index, values=totals.values, hole=0.55, sort=False, customdata=names,
                           marker=dict(colors=[DONUT_COLORS[c] for c in order], line=dict(color="white", width=2)),
                           texttemplate="%{percent:.0%}", textposition="inside", insidetextorientation="horizontal", hovertemplate="%{customdata}: " + sym + "%{value:,.2f} (%{percent})<extra></extra>"))
    fig.update_layout(annotations=[dict(text=f"<b>{sym}{totals.sum():,.0f}</b><br>spent", showarrow=False, font_size=16)])
    return _style(fig, 340)


def spending_pace(txns, sym=""):
    """Running total of spending through each month, to compare months."""
    df = pd.DataFrame([t for t in txns if t["type"] == "debit"])
    df["day"] = pd.to_datetime(df["date"]).dt.day
    df = df.groupby(["month", "day"])["amount"].sum().groupby(level=0).cumsum().reset_index()
    df["Month"] = df["month"].map(month_label)
    fig = px.line(df, x="day", y="amount", color="Month", markers=True, line_shape="hv",
                  color_discrete_sequence=PALETTE,
                  labels={"day": "Day of month", "amount": "Spent so far"})
    fig.update_traces(line_width=2, marker_size=8, hovertemplate="Day %{x}: " + sym + "%{y:,.2f} spent so far<extra></extra>")
    fig.update_layout(yaxis_tickformat=",", legend_title_text="")
    return _style(fig)


def top_merchants(txns, n=6, sym=""):
    """Where most of the money went."""
    df = pd.DataFrame([t for t in txns if t["type"] == "debit"])
    top = df.groupby("merchant")["amount"].sum().sort_values().tail(n)
    fig = go.Figure(go.Bar(x=top.values, y=top.index, orientation="h", marker_color=MONEY_IN,
                           texttemplate=sym + "%{x:,.0f}", textposition="outside",
                           hovertemplate="%{y}: " + sym + "%{x:,.2f}<extra></extra>"))
    fig.update_layout(xaxis_tickformat=",", xaxis_range=[0, top.max() * 1.2])
    return _style(fig)


def by_weekday(txns, sym=""):
    """Which days of the week you spend the most on."""
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    df = pd.DataFrame([t for t in txns if t["type"] == "debit"])
    df["day"] = pd.to_datetime(df["date"]).dt.dayofweek.map(lambda i: days[i])
    totals = df.groupby("day")["amount"].sum().reindex(days, fill_value=0)
    fig = go.Figure(go.Bar(x=days, y=totals.values, marker_color=MONEY_OUT,
                           hovertemplate="%{x}: " + sym + "%{y:,.2f}<extra></extra>"))
    fig.update_layout(yaxis_tickformat=",")
    return _style(fig)


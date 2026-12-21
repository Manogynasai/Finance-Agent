# Finance agent

A small app where you upload your bank statement (PDF or CSV) and ask questions like "how much did I spend on food in October?". I built it to learn how LLM agents, LangChain and MCP fit together.

## How it works

```
app.py (Streamlit UI, login)  -- auth.py (accounts in SQLite, one folder per user)
   |
agent.py  -- LLM (Groq / Gemini / Ollama, picked in .env)
   |
   | MCP (stdio)
   |
mcp_server.py  -- finance.py (reads the PDF/CSV, does the maths)
               -- privacy.py (masks and checks everything that goes out)
```

- `mcp_server.py` exposes my tools (spending by category, top merchants, income and expenses, list transactions) over MCP
- `agent.py` is an MCP client. It starts the server, loads the tools from it, and gives them to the LLM through LangChain. The LLM decides which tool to call
- the website has one chat for everything: spending questions and how-to questions (privacy, files, accounts). If no AI key is set, `help_bot.py` answers with simple built-in answers, so the site still works
- Since the tools are behind MCP, other MCP apps (Cursor, VS Code, Claude Desktop...) can use the same server
- The LLM is picked with one line in `.env`, so switching provider doesn't need code changes

## Privacy

Bank statements have your name, account number, IFSC, UPI ids etc. None of that should go to an LLM API.

- PDFs are read on your computer with pdfplumber. Only the transaction table is used; the top part with your name, account number and address is skipped
- the name is only looked for so it can be masked if it shows up anywhere
- the maths happens locally. The LLM only gets small results like `Food: 1,750.00`, never the statement itself
- transaction descriptions are never sent, because they can have other people's names in them (e.g. who you paid rent to)
- `privacy.py` masks card numbers, UPI ids, IFSC codes, long numbers and your name, including in the questions you type. Every tool result is checked before it's sent, and blocked if something personal is still in it
- if you use Ollama, nothing leaves your computer at all

`sample_statement.pdf` and `sample_statement.csv` are fake data for testing (Asha Verma isn't a real person). `make_sample_pdf.py` made the PDF from the CSV.

## Accounts

- users create an account with first name, last name, email and password (8+ characters with a number and a special character), then log in with their email. Passwords are stored as salted hashes (pbkdf2) in `users.db`, never as plain text
- each user's statement is saved in their own folder in `user_data/` (named with a hash of their email), and the app only ever loads the logged-in user's file. Users can delete it any time
- if anyone asks either chat for bank details (account number, IFSC, card, UPI id...) or about another user, it replies "Restricted information". This check happens before the question reaches the LLM, and the tools can't return those details anyway
- after logging in there's a dashboard: profile picture and name at the top (the picture follows the gender chosen in Settings), Settings for more details like city and a monthly budget, Logout, and a robot button at the bottom right that opens the chat bot
- "How do you want to check?" filters the dashboard by day of the week, month, year, or everything up to a date (today by default), and a Currency dropdown converts amounts (`currency.py`, live rates from the free Frankfurter API, approximate rates if it's unreachable)
- the chat bot answers general questions too (when the AI key is set), but refuses requests for personal/bank details and anything about hacking or getting around security
- the dashboard has Plotly graphs (`charts.py`): where your money went (donut), top places you spent, money in vs money out per month, and spending through the month, with a month filter
- this is demo-level login: there's no password reset or rate limiting yet

On Streamlit Community Cloud, `users.db` and `user_data/` are wiped whenever the app restarts, so accounts and uploads don't last. That's fine for a demo. For a real app you'd use a proper database.

## Setup

```
pip install -r requirements.txt
pytest
```

Copy `.env.example` to `.env` and pick an LLM. All three options are free:

- **Groq**: make a free key at console.groq.com/keys
- **Gemini**: make a free key at aistudio.google.com/apikey
- **Ollama**: install from ollama.com, run `ollama pull llama3.1`, no key needed

Use your own key and keep it in `.env` (it's in `.gitignore`, so it won't be pushed to GitHub).

Then run the web app:

```
streamlit run app.py
```

or chat in the terminal:

```
python agent.py sample_statement.pdf
```

Without a key the totals, chart and simple built-in chat answers still work. The key makes the chat smarter.

## Deploying on Streamlit Community Cloud

1. Push this folder to a GitHub repo (`.env`, `users.db` and `user_data/` are in `.gitignore`, so they stay out)
2. On share.streamlit.io, create an app from the repo with `app.py` as the main file
3. In the app's Settings > Secrets, add your key there instead of in `.env`:

```
LLM = "groq:openai/gpt-oss-120b"
GROQ_API_KEY = "your-key"
```

Streamlit makes these available as environment variables, so the code reads them the same way.

## Things I'd like to add

- support more bank PDF layouts (right now it expects a Date / Description / Debit / Credit table)
- better categories for merchants that aren't in the list
- budgets and alerts
- password reset and a real database

# Author - Aarya Kshetri



I built this as a personal learning project, for myself or for anyone who is interest in financial research for investments but does not completely understand financial jargons.

# 

# Stock Briefings

A beginner-friendly tool that turns SEC 10-K filings into plain-English company
briefings.



## What it does

Type a ticker → get a 3-section briefing (What they do / How they're doing /
Top 3 risks) pulled from the company's latest 10-K, plus a Q\&A box for
follow-up questions. Every Q\&A answer shows the source excerpts it's based on.



## Setup

```bash
# 1. Create a virtual env
python -m venv venv
source venv/bin/activate          # macOS/Linux
# venv\\\\Scripts\\\\activate           # Windows

# 2. Install deps
pip install -r requirements.txt

# 3. Configure your API key
cp .env.example .env
# Edit .env and paste your LLM API key (This project uses Groq)


# 4. Run it
python app.py
```

Open [http://localhost:5000](http://localhost:5000) and try a ticker. First run takes a minute because
it downloads the sentence-transformer model (\~90MB) and the SEC ticker database.
Subsequent runs are fast.





## Project layout

```
stock\\\_briefings/
├── app.py              # Flask routes
├── source\\\_utils.py     # EDGAR fetching + 10-K section parser (project-specific)
├── rag\\\_utils.py        # chunk / embed / top\\\_k (generic, from playbook)
├── llm.py              # Groq wrapper
├── briefing.py         # Prompts for pitch, risks, MD\\\&A, and follow-up Q\\\&A
├── templates/
│   └── index.html      # Single-page UI
├── requirements.txt
├── .env.example
└── .cache/             # Created on first run; holds tickers.json + filings
```





## How it works

1. **Resolve ticker.** `source\\\_utils.resolve\\\_ticker("AAPL")` hits SEC's ticker
database (cached) to get the CIK and company name.
2. **Fetch latest 10-K.** `get\\\_latest\\\_10k()` reads EDGAR's submissions JSON
for the company, finds the most recent 10-K, returns its URL.
3. **Parse sections.** `extract\\\_sections()` finds Item 1 (Business), Item 1A
(Risk Factors), and Item 7 (MD\&A) using regex boundaries, skipping past
the table of contents.
4. **Generate briefing.** Three LLM calls with the prompts in `briefing.py` —
pitch, risks, MD\&A summary — each written for a beginner audience.
5. **Index for Q\&A.** All section text gets chunked (800 chars, 100 overlap)
and embedded with `all-MiniLM-L6-v2` so the follow-up box can retrieve.
6. **Answer questions.** Top-4 chunks by cosine similarity + a refusal-aware
prompt that redirects buy/sell questions back to what the filings say.





## What to tweak

The prompts in `briefing.py` are the single highest-leverage thing to iterate
on. Read the output on a few tickers, notice where it still sounds like
corporate-speak or uses undefined jargon, and refine. Code changes won't fix
bad prompts.

Other knobs (per playbook section 10):

* Chunk size and overlap in `app.py` `/briefing` route
* `k` in `rag\\\_utils.top\\\_k()` call in `app.py` `/ask` route
* Embedding model in `rag\\\_utils.py` (upgrade to `bge-small-en-v1.5` when
quality matters more than speed)
* Max tokens per briefing section in `briefing.py`





## Troubleshooting

**"Could not parse sections from X's 10-K"** — some filings use unusual
formats. Try another ticker. Longer-term fix: use the `edgartools` PyPI
package instead of the custom regex parser.

**"Ticker not found"** — only US-listed companies that file with the SEC are
in the database. No ADRs, no mutual funds, no crypto.

**Slow first run** — the sentence-transformer model downloads on first use
(\~90MB), and the first briefing also has to download SEC's ticker database.
Second run is much faster. 

**413 / rate limit errors** — you're hitting a provider limit. Reduce
`MAX\\\_SECTION\\\_CHARS` in `briefing.py` or switch models.


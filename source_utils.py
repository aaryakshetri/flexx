"""EDGAR fetching and 10-K section parsing.

This is the project-specific part. The rest of the app is generic RAG scaffolding.
"""
import os
import re
import json
import requests
from bs4 import BeautifulSoup

# SEC requires a User-Agent with contact info. Put your real email here.
HEADERS = {"User-Agent": "Stock Briefings Learning Project contact@example.com"}

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
os.makedirs(CACHE_DIR, exist_ok=True)

_ticker_map = None


def _load_ticker_map():
    """Download and cache SEC's ticker -> CIK mapping (~900KB, rarely changes)."""
    global _ticker_map
    if _ticker_map is not None:
        return _ticker_map

    cache_path = os.path.join(CACHE_DIR, "tickers.json")
    if not os.path.exists(cache_path):
        url = "https://www.sec.gov/files/company_tickers.json"
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()
        with open(cache_path, "w") as f:
            f.write(response.text)

    with open(cache_path) as f:
        data = json.load(f)

    _ticker_map = {}
    for entry in data.values():
        _ticker_map[entry["ticker"].upper()] = {
            "cik": str(entry["cik_str"]).zfill(10),
            "name": entry["title"],
        }
    return _ticker_map


def resolve_ticker(ticker: str) -> dict:
    """Return {cik, name} for a ticker. Raises ValueError if not found."""
    mapping = _load_ticker_map()
    ticker = ticker.upper().strip()
    if ticker not in mapping:
        raise ValueError(f"Ticker '{ticker}' not found in SEC database.")
    return mapping[ticker]


def get_latest_10k(cik: str) -> dict:
    """Return {url, filing_date, accession} for the most recent 10-K."""
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    data = response.json()

    recent = data["filings"]["recent"]
    for i, form in enumerate(recent["form"]):
        if form == "10-K":
            accession = recent["accessionNumber"][i]
            primary_doc = recent["primaryDocument"][i]
            filing_date = recent["filingDate"][i]
            clean_accession = accession.replace("-", "")
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f"{int(cik)}/{clean_accession}/{primary_doc}"
            )
            return {
                "url": filing_url,
                "filing_date": filing_date,
                "accession": accession,
            }
    raise ValueError(f"No 10-K filing found for CIK {cik}")


def fetch_filing(url: str, cache_key: str = None) -> str:
    """Fetch filing HTML. Cache locally by cache_key to avoid re-downloads."""
    if cache_key:
        cache_path = os.path.join(CACHE_DIR, f"{cache_key}.html")
        if os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                return f.read()

    response = requests.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    text = response.text

    if cache_key:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(text)

    return text


# --- Section parsing ---------------------------------------------------------
#
# 10-Ks have a legally mandated structure with numbered Items. We want:
#   Item 1   — Business              (what does the company do)
#   Item 1A  — Risk Factors          (what could go wrong)
#   Item 7   — Management's Discussion and Analysis (how they're doing)
#
# The tricky part: the Table of Contents *also* contains "Item 1", "Item 1A",
# etc. We skip the first 5% of the document to get past the TOC.
#
# The word-boundary tricks in the regexes below distinguish "Item 1" from
# "Item 1A" and "Item 10":
#   - \b after "1" matches only when the next char is non-word (., space)
#     so "Item 1A" doesn't match and "Item 10" doesn't match.

SECTION_BOUNDARIES = {
    "business":      (r"item\s*1\b(?!\s*[aA])",  r"item\s*1\s*[aA]\b"),
    "risk_factors":  (r"item\s*1\s*[aA]\b",      r"item\s*1\s*[bB]\b"),
    "mdna":          (r"item\s*7\b(?!\s*[aA])",  r"item\s*7\s*[aA]\b"),
}


def extract_sections(html: str) -> dict:
    """Extract Business, Risk Factors, and MD&A sections from a 10-K."""
    
    # Detect whether the filing is XML/XBRL
    parser = "xml" if html.lstrip().startswith("<?xml") else "lxml"
    print("-----------------------")
    print(parser)
    soup = BeautifulSoup(html, parser)

    for tag in soup(["script", "style"]):
        tag.decompose()

    text = soup.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n", "\n\n", text)

    toc_cutoff = len(text) // 20
    body = text[toc_cutoff:]
    out = {}

    for name, (start_pat, end_pat) in SECTION_BOUNDARIES.items():
        starts = list(re.finditer(start_pat, body, re.IGNORECASE))
        ends = list(re.finditer(end_pat, body, re.IGNORECASE))

        section_text = None  # IMPORTANT: initialize

        for s in starts:
            for e in ends:
                if e.start() > s.start():
                    candidate = body[s.end():e.start()].strip()

                    if len(candidate) > 500:
                        section_text = candidate
                        break

            if section_text:
                break

        if section_text is not None:
            out[name] = section_text
    
    return out

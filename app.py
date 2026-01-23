"""Flask app for the Stock Briefings tool."""
import os
from flask import Flask, render_template, request, jsonify

from source_utils import resolve_ticker, get_latest_10k, fetch_filing, extract_sections
from rag_utils import chunk, embed, top_k
from briefing import build_briefing, answer_question

# Bulletproof init — works regardless of where you run `python app.py` from
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

# In-memory store keyed by ticker.
# Each entry: {company_name, filing_date, sections, briefing,
#              chunks, embs, metadata}
STORE = {}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/briefing", methods=["POST"])
def briefing():
    data = request.get_json() or {}
    ticker = (data.get("ticker") or "").upper().strip()
    if not ticker:
        return jsonify({"error": "No ticker provided"}), 400

    # Cache hit — return what we already built this session
    if ticker in STORE:
        return jsonify(_briefing_response(ticker))

    try:
        # 1. Resolve ticker -> CIK
        info = resolve_ticker(ticker)

        # 2. Locate and download the most recent 10-K
        filing = get_latest_10k(info["cik"])
        html = fetch_filing(filing["url"], cache_key=f"{ticker}_10k")

        # 3. Parse the three sections we care about
        sections = extract_sections(html)
        if not sections:
            return jsonify({
                "error": (
                    f"Could not parse sections from {ticker}'s 10-K. "
                    "The filing format may be unusual — try another ticker."
                )
            }), 500

        # 4. Generate the briefing (3 LLM calls)
        briefing_data = build_briefing(sections)

        # 5. Chunk + embed all sections so the Q&A box works
        all_chunks, all_meta = [], []
        for section_name, section_text in sections.items():
            for c in chunk(section_text, n=800, overlap=100):
                all_chunks.append(c)
                all_meta.append({"section": section_name, "ticker": ticker})
        embs = embed(all_chunks) if all_chunks else None

        STORE[ticker] = {
            "company_name": info["name"],
            "filing_date": filing["filing_date"],
            "sections": sections,
            "briefing": briefing_data,
            "chunks": all_chunks,
            "embs": embs,
            "metadata": all_meta,
        }
        return jsonify(_briefing_response(ticker))

    except ValueError as e:
        # Ticker not found, no 10-K on file, etc.
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        # Network failure, EDGAR hiccup, parse error, etc.
        return jsonify({"error": f"Unexpected error: {e}"}), 500


def _briefing_response(ticker):
    entry = STORE[ticker]
    return {
        "ticker": ticker,
        "company_name": entry["company_name"],
        "filing_date": entry["filing_date"],
        "briefing": entry["briefing"],
        "sections_found": list(entry["sections"].keys()),
    }


@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json() or {}
    ticker = (data.get("ticker") or "").upper().strip()
    question = (data.get("question") or "").strip()

    if not ticker or ticker not in STORE:
        return jsonify({"error": "Generate a briefing first."}), 400
    if not question:
        return jsonify({"error": "No question provided."}), 400

    entry = STORE[ticker]
    if entry["embs"] is None:
        return jsonify({"error": "No indexed content for this ticker."}), 500

    # Retrieve top chunks (with section metadata)
    results = top_k(
        question,
        entry["chunks"],
        entry["embs"],
        k=4,
        metadata=entry["metadata"],
    )

    answer = answer_question(question, results)

    sources = [
        {
            "section": meta["section"],
            "excerpt": text[:350] + ("..." if len(text) > 350 else ""),
            "score": round(score, 3),
        }
        for text, meta, score in results
    ]
    return jsonify({"answer": answer, "sources": sources})


if __name__ == "__main__":
    app.run(debug=True, port=5000)

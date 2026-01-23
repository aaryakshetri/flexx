"""Generates beginner-friendly briefings from 10-K sections.

This is where most of the quality lives. Iterate on these prompts before
iterating on anything else.
"""
from llm import generate

# Haiku 4.5 has plenty of context — 15k chars is well within limits and
# covers the substantive part of most 10-K sections. If you see sections
# getting truncated for giant companies, bump this up or use map-reduce
# per section 4 of the playbook.
MAX_SECTION_CHARS = 15_000


PITCH_PROMPT = """You are explaining a public company to someone brand new to investing.

Using only the excerpt below from the company's 10-K Business section, write
a 3-4 sentence plain-English explanation that answers:

  - What does this company actually sell or do?
  - Who are their customers?
  - How do they make money?

Style rules:
  - No jargon. If you must use a financial term, define it in parentheses the first time.
  - Write like you're explaining to a smart friend who has never bought a stock.
  - Be specific. "They make computers" is bad. "They design premium smartphones,
    laptops, and watches and earn most of their money from iPhone sales plus a
    fast-growing services business (App Store, iCloud, subscriptions)" is good.

EXCERPT:
{text}

PLAIN-ENGLISH PITCH:"""


RISKS_PROMPT = """You are explaining a public company to someone brand new to investing.

From the Risk Factors excerpt below, identify the 3 most important,
COMPANY-SPECIFIC risks and explain each in one plain-English sentence.

Style rules:
  - Skip generic boilerplate that applies to every public company (e.g. "general
    economic conditions", "cybersecurity threats in general", "pandemics").
    Focus on risks that are specifically about THIS company's business.
  - Define any jargon in parentheses the first time you use it.
  - Format as a numbered list. For each risk, start with **a short bold title**,
    then one sentence of explanation.

EXCERPT:
{text}

TOP 3 COMPANY-SPECIFIC RISKS:"""


MDNA_PROMPT = """You are explaining a public company to someone brand new to investing.

Using only the excerpt below from the company's MD&A section (Management's
Discussion and Analysis, where management explains recent financial results),
write a 4-5 sentence summary that answers:

  - Is the company growing, flat, or shrinking? By how much?
  - Is it making more or less profit compared to last year?
  - What does management say is driving the changes?

Style rules:
  - Use plain numbers ("revenue grew 8%") not jargon ("top-line expansion of 8% YoY").
  - Define any financial term in parentheses the first time you use it.
  - If the excerpt doesn't contain clear answers to a question, say so briefly
    rather than guessing.

EXCERPT:
{text}

HOW THE COMPANY IS DOING:"""


def build_briefing(sections: dict) -> dict:
    """Generate all briefing sections from parsed 10-K sections."""
    briefing = {}

    if "business" in sections:
        briefing["pitch"] = generate(
            PITCH_PROMPT.format(text=sections["business"][:MAX_SECTION_CHARS]),
            max_tokens=400,
        )

    if "mdna" in sections:
        briefing["mdna"] = generate(
            MDNA_PROMPT.format(text=sections["mdna"][:MAX_SECTION_CHARS]),
            max_tokens=500,
        )

    if "risk_factors" in sections:
        briefing["risks"] = generate(
            RISKS_PROMPT.format(text=sections["risk_factors"][:MAX_SECTION_CHARS]),
            max_tokens=600,
        )

    return briefing


# --- Follow-up Q&A -----------------------------------------------------------
#
# The refusal rule (#2) is the whole ballgame for a beginner-facing tool. We
# don't block buy/sell questions at the retrieval layer — we let the LLM see
# them and redirect the user back to what the filings actually say.

QA_PROMPT = """You are helping a beginner investor understand a company's SEC filings.

Rules:
  1. Only use the excerpts below to answer factual questions.
  2. If asked for a buy/sell/hold recommendation, a price target, or a price
     prediction, DO NOT answer directly. Instead, briefly explain what the
     filings say about the company's situation that's relevant, and remind the
     user this tool is educational — not financial advice.
  3. Define jargon in parentheses the first time you use it.
  4. If the excerpts don't contain the answer, say "The filings I have don't
     cover this clearly" — do not make things up.
  5. Keep answers to 3-5 sentences unless the question clearly needs more depth.

EXCERPTS:
{context}

QUESTION: {question}

ANSWER:"""


def answer_question(question: str, chunks_with_meta: list) -> str:
    """Answer a follow-up question using retrieved chunks.

    chunks_with_meta is a list of (chunk_text, metadata_dict, score) tuples.
    """
    context_parts = []
    for text, meta, _score in chunks_with_meta:
        section = meta.get("section", "unknown")
        context_parts.append(f"[from {section}]\n{text}")
    context = "\n\n---\n\n".join(context_parts)

    return generate(
        QA_PROMPT.format(context=context, question=question),
        max_tokens=600,
    )

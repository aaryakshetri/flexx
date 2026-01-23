from sentence_transformers import SentenceTransformer
import numpy as np

# Load once at module level — NEVER inside a request handler (slow)
model = SentenceTransformer("all-MiniLM-L6-v2")


def chunk(text, n=800, overlap=100):
    """Overlap is critical — preserves context across chunk boundaries."""
    chunks = []
    i = 0
    while i < len(text):
        chunks.append(text[i:i + n])
        i += n - overlap
    return chunks


def embed(texts):
    return model.encode(texts, normalize_embeddings=True)


def top_k(query, chunks, embs, k=4, metadata=None):
    """Return top-k chunks by cosine similarity.

    If metadata is provided, returns list of (chunk, meta, score).
    Otherwise returns list of (chunk, score).
    """
    q = model.encode([query], normalize_embeddings=True)[0]
    sims = embs @ q
    idx = sims.argsort()[-k:][::-1]
    if metadata is not None:
        return [(chunks[i], metadata[i], float(sims[i])) for i in idx]
    return [(chunks[i], float(sims[i])) for i in idx]

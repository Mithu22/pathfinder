"""Step 1 sanity check: do similar meanings really score higher than unrelated ones?

uv run python scripts/embed_demo.py
"""

from pathfinder.match.embed import cosine, embed_passages, embed_query

query = "Backend engineer: Python, Postgres, distributed systems, REST APIs"
passages = [
    "Build event-streaming services on Kafka and a relational database",  # similar, few shared words
    "Senior backend developer for our payments API platform",  # similar
    "Frontend designer crafting pixel-perfect React interfaces",  # different
    "Registered nurse for night shifts in the ICU",  # unrelated
]

q = embed_query(query)
vectors = embed_passages(passages)
print(f"query vector: {len(q)} numbers, first five {[round(float(x), 3) for x in q[:5]]}\n")
for text, v in sorted(zip(passages, vectors), key=lambda tv: -cosine(q, tv[1])):
    print(f"{cosine(q, v):.3f}  {text}")

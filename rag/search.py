"""질문 벡터와 가까운 chunk top-k 검색."""
import json
import math


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search(conn, query_vec, k=4):
    # shortcut: 모든 chunk를 파이썬에서 비교함, 글이 수천 개를 넘으면 벡터 DB(faiss, sqlite-vec 등)로 교체
    rows = conn.execute(
        "SELECT c.post_id, c.chunk_index, c.text, c.embedding, p.title "
        "FROM chunks c JOIN posts p ON p.id = c.post_id WHERE c.embedding IS NOT NULL"
    ).fetchall()
    hits = [
        {
            "post_id": r["post_id"],
            "title": r["title"],
            "chunk_index": r["chunk_index"],
            "text": r["text"],
            "score": cosine(query_vec, json.loads(r["embedding"])),
        }
        for r in rows
    ]
    hits.sort(key=lambda h: h["score"], reverse=True)
    return hits[:k]


def rank_posts(conn, query_vec):
    """글 단위 순위: 같은 글의 chunk는 가장 높은 점수 하나로 친다. -> [(post_id, title, score)]"""
    best = {}
    for h in search(conn, query_vec, k=10_000):
        best.setdefault(h["post_id"], (h["post_id"], h["title"], h["score"]))
    return list(best.values())

"""키 없이 돌아가는 확인: python -m rag.test_answer"""
import sqlite3

import db
from rag.answer import NO_EVIDENCE, NO_INDEX, ask
from rag.documents import index_all
from rag.search import cosine

WORDS = ["pintos", "malloc", "rag", "flask"]


def fake_embed(texts):  # 키워드 개수 벡터
    return [[t.lower().count(w) for w in WORDS] for t in texts]


calls = []


def fake_chat(messages):
    calls.append(messages)
    return "답변 [1]"


assert abs(cosine([1, 0], [1, 0]) - 1) < 1e-9 and cosine([1, 0], [0, 1]) == 0 and cosine([0, 0], [1, 0]) == 0

conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
conn.executescript(db.SCHEMA)
conn.executemany("INSERT INTO posts (title, author, body) VALUES (?, 'a', ?)", [
    ("pintos 정리", "pintos 스레드 pintos 스케줄링"),
    ("malloc 후기", "malloc free list"),
    ("rag 소개", "rag 검색 후 답변"),
])

# 인덱스가 없으면 LLM을 부르지 않는다
assert ask(conn, "pintos?", fake_embed, fake_chat)["answer"] == NO_INDEX and not calls

index_all(conn, fake_embed)

# 관련 글이 있으면: 출처 붙여 답변, 프롬프트에 근거 포함
r = ask(conn, "pintos 스케줄링?", fake_embed, fake_chat, min_score=0.5)
assert r["grounded"] and r["sources"][0]["title"] == "pintos 정리" and r["sources"][0]["ref"] == 1
assert all(s["score"] >= 0.5 for s in r["sources"])
assert "[1] pintos 정리" in calls[-1][1]["content"] and "pintos 스케줄링?" in calls[-1][1]["content"]

# 관련 글이 없으면: 근거 없음, LLM 호출 안 함
n = len(calls)
r = ask(conn, "flask 라우트?", fake_embed, fake_chat, min_score=0.5)
assert r == {"answer": NO_EVIDENCE, "grounded": False, "sources": []} and len(calls) == n
print("ok")

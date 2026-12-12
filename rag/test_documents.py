"""키 없이 돌아가는 확인: python -m rag.test_documents"""
import json
import sqlite3

import db
from rag.documents import chunk_text, index_all, post_to_document

# chunk: 크기 제한, 문장 보존, 겹침
text = " ".join(f"{i}번째 문장입니다." for i in range(100))
chunks = chunk_text(text, size=100)
assert all(len(c) <= 100 for c in chunks), chunks
assert all(c.endswith("입니다.") for c in chunks)
first_last = chunks[0].split(".")[-2].strip() + "."
assert chunks[1].startswith(first_last), (chunks[0], chunks[1])  # 겹침
assert chunk_text("짧은 글") == ["짧은 글"]
assert all(len(c) <= 50 for c in chunk_text("가" * 130, size=50))

# 문서 변환
doc = post_to_document({"title": "T", "author": "A", "tags": "x,y", "body": "본문"}, [{"author": "B", "body": "댓글"}])
assert "제목: T" in doc and "태그: x,y" in doc and "- B: 댓글" in doc

# 전체 인덱싱 (가짜 임베딩, 메모리 DB)
conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
conn.executescript(db.SCHEMA)
conn.execute("INSERT INTO posts (title, author, body) VALUES ('제목', '나', ?)", (text,))
n_chunks, n_posts = index_all(conn, lambda ts: [[float(len(t))] for t in ts])
rows = conn.execute("SELECT text, embedding FROM chunks ORDER BY chunk_index").fetchall()
assert n_posts == 1 and n_chunks == len(rows) > 1
assert rows[1]["text"].startswith("[제목] ")
assert json.loads(rows[0]["embedding"]) == [float(len(rows[0]["text"]))]
print("ok")

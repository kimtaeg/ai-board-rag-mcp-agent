"""키 없이 돌아가는 확인: python -m rag.test_documents"""
import json
import sqlite3

import db
from rag.documents import chunk_text, index_all, post_to_document

# chunk (recursive): 크기 제한, 문장 경계, 15% 겹침
text = " ".join(f"{i}번째 문장입니다." for i in range(100))
chunks = chunk_text(text, size=100)
assert len(chunks) > 1 and all(len(c) <= 100 for c in chunks), chunks
assert all(c.endswith("입니다.") for c in chunks)  # 문장 중간에서 끊지 않음
for prev, cur in zip(chunks, chunks[1:]):
    head = cur.split("번째 문장입니다.")[0]
    assert head.split()[-1] in prev, (prev, cur)  # 다음 chunk가 앞 chunk 끝부분으로 시작
assert chunk_text("짧은 글") == ["짧은 글"]
assert all(len(c) <= 50 for c in chunk_text("가" * 130, size=50))  # 구분자 없으면 글자 수로

# recursive: 문단이 size 안에 들어가면 문단 단위로, 문장 단위로 쪼개지 않음
para = "첫 문장. 둘째 문장.\n\n셋째 문장. 넷째 문장."
assert chunk_text(para, size=20, overlap_ratio=0) == ["첫 문장. 둘째 문장.", "셋째 문장. 넷째 문장."]
assert chunk_text(para, size=500) == [para]  # 전체가 들어가면 안 쪼갬
# 긴 문단만 문장 단위로 더 쪼개고, 남는 자리에는 다음 문단을 이어 붙임
long_para = "가" * 30 + ". " + "나" * 30 + ".\n\n짧은 문단."
assert chunk_text(long_para, size=40, overlap_ratio=0) == ["가" * 30 + ".", "나" * 30 + ".\n짧은 문단."]
# 겹침: 기본 15% -> size 100이면 15자 이내, 단어 중간에서 시작하지 않음
c = chunk_text("가나다 " * 200, size=100)
assert all(len(x) <= 100 for x in c) and all(x.startswith("가나다") for x in c)
for prev, cur in zip(c, c[1:]):  # cur 앞 k글자(1~15, 단어 단위)가 prev의 끝과 같다
    assert any(prev.endswith(cur[:k]) and cur[k] == " " for k in range(1, 16)), (prev, cur)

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

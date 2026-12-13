"""게시글 -> RAG 문서 -> chunk -> 임베딩 저장 (chunks 테이블)."""
import json
import re

CHUNK_SIZE = 300  # 글자 수
OVERLAP_RATIO = 0.15  # 앞 chunk 끝부분을 chunk 크기의 15%(45자)만큼 다음 chunk에 겹쳐 넣음
# Recursive 분할: 문단 -> 줄 -> 문장 -> 단어 순으로, 큰 단위가 size를 넘을 때만 더 작게 나눈다
SEPARATORS = [r"\n\s*\n", r"\n", r"(?<=[.!?])\s+", r" +"]


def post_to_document(post, comments=()):
    """게시글(+댓글)을 검색용 텍스트 하나로 만든다."""
    lines = [f"제목: {post['title']}", f"작성자: {post['author']}"]
    if post["tags"]:
        lines.append(f"태그: {post['tags']}")
    lines += ["", post["body"]]
    if comments:
        lines += ["", "댓글:"] + [f"- {c['author']}: {c['body']}" for c in comments]
    return "\n".join(lines)


def _split(text, size, separators):
    """큰 구분자부터 시도해서, size보다 긴 조각만 더 작은 구분자로 다시 나눈다."""
    if len(text) <= size:
        return [text]
    if not separators:  # 더 나눌 구분자가 없으면 글자 수로 자른다
        return [text[i:i + size] for i in range(0, len(text), size)]
    sep, rest = separators[0], separators[1:]
    parts = [p.strip() for p in re.split(sep, text) if p.strip()]
    if len(parts) <= 1:
        return _split(text, size, rest)
    joiner = "\n" if sep.startswith(r"\n") else " "  # 문단·줄로 나눈 건 줄바꿈으로 다시 이음
    chunks, current = [], ""
    for part in parts:
        for piece in _split(part, size, rest):
            candidate = f"{current}{joiner}{piece}" if current else piece
            if len(candidate) <= size:
                current = candidate
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks


def _tail(text, n):
    """text의 마지막 n글자 이내를, 단어 중간에서 시작하지 않게 잘라 낸다."""
    tail = text[-n:]
    space = tail.find(" ")
    return tail[space + 1:] if len(text) > n and 0 <= space < len(tail) - 1 else tail


def chunk_text(text, size=CHUNK_SIZE, overlap_ratio=OVERLAP_RATIO):
    """Recursive 분할 후, 앞 chunk의 끝부분(size의 overlap_ratio만큼)을 다음 chunk 앞에 붙인다.
    결과 chunk는 모두 size 글자 이하."""
    overlap = int(size * overlap_ratio)
    base = _split(text.strip(), size - overlap - 1, SEPARATORS)  # -1: 겹친 부분과 잇는 공백
    if not overlap:
        return base
    return base[:1] + [f"{_tail(prev, overlap)} {cur}" for prev, cur in zip(base, base[1:])]


def post_chunks(conn, post_id):
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        return []
    comments = conn.execute("SELECT author, body FROM comments WHERE post_id = ? ORDER BY id", (post_id,)).fetchall()
    doc = post_to_document(post, comments)
    # 어느 chunk든 무슨 글인지 알 수 있게 제목을 붙여 둔다
    return [c if i == 0 else f"[{post['title']}] {c}" for i, c in enumerate(chunk_text(doc))]


def index_post(conn, post_id, embed_fn):
    """한 게시글의 chunk를 다시 만들고 임베딩해서 저장한다."""
    chunks = post_chunks(conn, post_id)
    vectors = embed_fn(chunks)
    conn.execute("DELETE FROM chunks WHERE post_id = ?", (post_id,))
    conn.executemany(
        "INSERT INTO chunks (post_id, chunk_index, text, embedding) VALUES (?, ?, ?, ?)",
        [(post_id, i, text, json.dumps(vec)) for i, (text, vec) in enumerate(zip(chunks, vectors))],
    )
    return len(chunks)


def index_all(conn, embed_fn):
    ids = [r["id"] for r in conn.execute("SELECT id FROM posts ORDER BY id")]
    return sum(index_post(conn, pid, embed_fn) for pid in ids), len(ids)

"""게시글 -> RAG 문서 -> chunk -> 임베딩 저장 (chunks 테이블)."""
import json
import re

CHUNK_SIZE = 300  # 글자 수
OVERLAP_SENTENCES = 1  # 다음 chunk에 앞 chunk의 마지막 문장을 겹쳐 넣음


def post_to_document(post, comments=()):
    """게시글(+댓글)을 검색용 텍스트 하나로 만든다."""
    lines = [f"제목: {post['title']}", f"작성자: {post['author']}"]
    if post["tags"]:
        lines.append(f"태그: {post['tags']}")
    lines += ["", post["body"]]
    if comments:
        lines += ["", "댓글:"] + [f"- {c['author']}: {c['body']}" for c in comments]
    return "\n".join(lines)


def split_sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def chunk_text(text, size=CHUNK_SIZE, overlap=OVERLAP_SENTENCES):
    """문장 단위로 size 글자 이하가 되게 묶는다. size보다 긴 문장은 잘라서 넣는다."""
    sentences = []
    for s in split_sentences(text):
        sentences += [s[i:i + size] for i in range(0, len(s), size)]

    chunks, current = [], []
    for s in sentences:
        if current and len(" ".join(current + [s])) > size:
            chunks.append(" ".join(current))
            current = current[-overlap:] if overlap else []
            if len(" ".join(current + [s])) > size:
                current = []
        current.append(s)
    if current:
        chunks.append(" ".join(current))
    return chunks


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

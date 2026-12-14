"""RAG 질의응답: 검색 -> 근거 확인 -> 출처 번호를 단 답변."""
from rag.llm import chat, embed
from rag.search import search

# rag/eval.py 결과(2026-12-14, text-embedding-3-small, seed 30개)로 정함. 글이 많아지면 다시 돌려서 조정.
# k=5: 정답 포함 94%, 프롬프트에 들어가는 글 평균 3.2개. k=8은 100%지만 이득 본 질문이 1개뿐이고
# 관련 없는 글이 섞여 답이 애매해지는 경우가 있어 일반적인 범위(3~5)로 둠
TOP_K = 5
# 정답 글 최저 점수 0.329 / 근거 없는 질문 최고 점수 0.308 사이. 이보다 낮은 chunk는 근거로 안 씀
MIN_SCORE = 0.32

NO_INDEX = "아직 검색할 문서가 없습니다. python -m rag.build_index로 게시글을 먼저 임베딩해 주세요."
NO_EVIDENCE = "게시글에서 이 질문에 답할 근거를 찾지 못했습니다."

SYSTEM_PROMPT = """너는 게시판 도우미다. 아래 [번호] 게시글 내용만 근거로 한국어로 답한다.
- 문장마다 근거가 된 게시글 번호를 [1]처럼 붙인다.
- 게시글에 없는 내용은 지어내지 않는다.
- 게시글만으로 답하기 부족하면 "게시글만으로는 답하기 어렵습니다"라고 말하고, 알 수 있는 부분만 답한다."""


def build_prompt(question, hits):
    context = "\n\n".join(f"[{i}] {h['title']}\n{h['text']}" for i, h in enumerate(hits, 1))
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"게시글:\n{context}\n\n질문: {question}"},
    ]


def ask(conn, question, embed_fn=embed, chat_fn=chat, k=TOP_K, min_score=MIN_SCORE):
    if conn.execute("SELECT 1 FROM chunks WHERE embedding IS NOT NULL LIMIT 1").fetchone() is None:
        return {"answer": NO_INDEX, "grounded": False, "sources": []}

    hits = [h for h in search(conn, embed_fn([question])[0], k) if h["score"] >= min_score]
    if not hits:
        return {"answer": NO_EVIDENCE, "grounded": False, "sources": []}

    answer = chat_fn(build_prompt(question, hits))
    # 출처 번호 [n]은 hits 순서와 같다
    sources = [
        {"ref": i, "post_id": h["post_id"], "title": h["title"], "score": round(h["score"], 3), "snippet": h["text"][:120]}
        for i, h in enumerate(hits, 1)
    ]
    return {"answer": answer, "grounded": True, "sources": sources}

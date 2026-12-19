"""전체 게시글을 chunk + 임베딩으로 저장한다: python -m rag.build_index"""
from db import get_conn, init_db
from rag.documents import index_all
from rag.llm import LLMNotConfigured, embed

if __name__ == "__main__":
    init_db()
    try:
        with get_conn() as conn:
            n_chunks, n_posts = index_all(conn, embed)
    except LLMNotConfigured as e:
        raise SystemExit(f"{e} .env.example을 보고 .env를 채워 주세요.")
    print(f"게시글 {n_posts}개 -> chunk {n_chunks}개 임베딩 저장 완료")

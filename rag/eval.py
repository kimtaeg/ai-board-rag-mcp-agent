"""top-k와 MIN_SCORE를 정하기 위한 검색 평가: python -m rag.eval

seed 글 기준으로 정답 글 번호를 붙인 질문으로 검색만 돌린다(LLM 답변은 안 만듦, 임베딩 1번 호출).
필요: .env에 OPENAI_API_KEY, seed.py와 python -m rag.build_index를 먼저 실행.
"""
from db import get_conn
from rag.llm import LLMNotConfigured, embed
from rag.search import rank_posts

# (질문, 정답 게시글 id들) - seed.py의 POSTS 순서대로 id 1~33 (31~33은 여러 chunk로 나뉘는 긴 글)
ANSWERABLE = [
    ("우선순위 역전 문제는 어떻게 해결해?", {2}),
    ("timer_sleep에서 busy waiting 없애는 법", {3}),
    ("fork 구현할 때 intr_frame은 어떻게 넘겨?", {5}),
    ("lazy loading이 뭐야?", {6}),
    ("swap disk에 페이지 내보내는 방식", {7}),
    ("malloc 점수 올리려면 free list를 어떻게 관리해?", {8, 9, 10}),
    ("레드블랙트리 삽입하고 나서 회전은 언제 해?", {11}),
    ("가중치 있는 그래프 최단 경로 구하는 법", {14}),
    ("배낭 문제 메모리 줄이기", {15}),
    ("rdi rsi 레지스터는 무슨 역할이야?", {16}),
    ("TLB가 하는 일", {17}),
    ("웹서버에서 CGI 동적 컨텐츠 처리", {18}),
    ("프록시 캐시 동기화는 어떻게 했어?", {19}),
    ("SQLite에서 외래 키가 안 먹어요", {22}),
    ("임베딩 유사도 계산 방법", {25}),
    ("chunk overlap은 왜 줘?", {26}),
    ("에이전트가 같은 도구를 계속 부르면 어떻게 막아?", {28}),
    ("pintos 시스템 콜은 어떤 순서로 만들었어?", {4, 5, 31}),
    # 긴 글의 뒷부분 문단에만 답이 있는 질문
    ("프로그램 인자를 스택에 쌓을 때 정렬은 어떻게 해?", {31}),
    ("자식 프로세스가 종료 상태를 넘기기 전에 사라지면 어떻게 해?", {31}),
    ("실행 중인 파일에 쓰기를 막는 방법", {31}),
    ("B+Tree가 범위 검색에 유리한 이유", {32}),
    ("복합 인덱스 컬럼 순서는 어떻게 정해?", {32}),
    ("컨디션 변수 기다릴 때 왜 while로 다시 확인해?", {33}),
    ("데드락이 생기는 조건", {33}),
]
# 게시판에 근거가 없는 질문: 여기서는 아무것도 MIN_SCORE를 넘지 않아야 좋다
UNANSWERABLE = [
    "쿠버네티스에 배포하는 방법 알려줘",
    "토마토 파스타 맛있게 만드는 법",
    "리액트 useEffect 의존성 배열",
    "주식 배당금 세금은 얼마야?",
    "자바 스프링 시큐리티 설정",
]

KS = [1, 2, 3, 4, 5, 6, 8]
THRESHOLDS = [0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]


def post_ranking(conn, vec):
    return [(pid, score) for pid, _, score in rank_posts(conn, vec)]


def main():
    conn = get_conn()
    if conn.execute("SELECT COUNT(*) FROM chunks WHERE embedding IS NOT NULL").fetchone()[0] == 0:
        raise SystemExit("임베딩이 없습니다. python -m rag.build_index를 먼저 실행하세요.")
    questions = [q for q, _ in ANSWERABLE] + UNANSWERABLE
    try:
        vecs = embed(questions)
    except LLMNotConfigured as e:
        raise SystemExit(f"{e} .env.example을 보고 .env를 채워 주세요.")
    ranks = [post_ranking(conn, v) for v in vecs]
    ans, unans = ranks[:len(ANSWERABLE)], ranks[len(ANSWERABLE):]

    print("\n[질문별] 정답 글 순위와 점수, 1등 글 점수")
    for (q, gold), r in zip(ANSWERABLE, ans):
        pos = next(i for i, (pid, _) in enumerate(r, 1) if pid in gold)
        print(f"  정답 {pos}위 ({r[pos - 1][1]:.3f})  1등 {r[0][1]:.3f}  {q}")
    for q, r in zip(UNANSWERABLE, unans):
        print(f"  [근거없음] 1등 {r[0][1]:.3f}  {q}")

    print("\n[top-k] 정답 글이 k개 안에 드는 비율(recall), 그때 같이 들어오는 오답 글 수 평균")
    for k in KS:
        recall = sum(any(pid in gold for pid, _ in r[:k]) for (_, gold), r in zip(ANSWERABLE, ans)) / len(ans)
        noise = sum(sum(pid not in gold for pid, _ in r[:k]) for (_, gold), r in zip(ANSWERABLE, ans)) / len(ans)
        print(f"  k={k}: recall {recall:.0%}, 오답 {noise:.1f}개")

    print("\n[MIN_SCORE] 정답을 놓치는 비율 vs 근거 없는 질문을 걸러내는 비율")
    for t in THRESHOLDS:
        miss = sum(not any(pid in gold and s >= t for pid, s in r) for (_, gold), r in zip(ANSWERABLE, ans)) / len(ans)
        blocked = sum(r[0][1] < t for r in unans) / len(unans)
        print(f"  {t:.2f}: 정답 놓침 {miss:.0%}, 근거없음 차단 {blocked:.0%}")

    lo = min(max(s for pid, s in r if pid in gold) for (_, gold), r in zip(ANSWERABLE, ans))
    hi = max(r[0][1] for r in unans)
    print(f"\n정답 점수 최저 {lo:.3f} / 근거없음 1등 점수 최고 {hi:.3f}")
    if lo > hi:
        print(f"-> MIN_SCORE를 {hi:.3f}~{lo:.3f} 사이로 두면 둘 다 완벽하게 나뉜다.")
    else:
        print("-> 두 점수대가 겹친다. 위 표에서 '정답 놓침'과 '근거없음 차단' 사이 균형점을 고른다.")
    print("-> top-k는 recall이 더 오르지 않는 가장 작은 k를 고른다.")


if __name__ == "__main__":
    main()

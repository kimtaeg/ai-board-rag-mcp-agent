# 게시글 33개 넣기 (실행할 때마다 posts/comments/chunks를 비우고 다시 넣음)
from db import get_conn, init_db

AUTHORS = ["민성", "태균", "지수", "현우", "서연"]

# (제목, 태그, 본문)
POSTS = [
    ("Pintos 스레드 우선순위 스케줄링 정리", "pintos,os,scheduling",
     "ready_list를 우선순위 순으로 정렬해 넣고, 더 높은 우선순위 스레드가 생기면 바로 yield 하도록 바꿨다. "
     "thread_create와 thread_set_priority 끝에서 선점 여부를 확인하는 게 핵심이었다."),
    ("Priority donation이 필요한 이유", "pintos,os,lock",
     "낮은 우선순위 스레드가 lock을 잡고 있으면 높은 우선순위 스레드가 무한정 기다리는 priority inversion이 생긴다. "
     "lock을 기다리는 스레드가 holder에게 우선순위를 빌려주고, nested donation은 최대 8단계까지 따라간다."),
    ("Alarm clock에서 busy waiting 없애기", "pintos,os,timer",
     "timer_sleep에서 while 루프로 yield 하던 걸 sleep_list에 깨어날 tick과 함께 넣고 block 하도록 바꿨다. "
     "timer_interrupt에서 깨어날 시간이 된 스레드만 unblock 하니 idle tick이 크게 늘었다."),
    ("Pintos 시스템 콜 구현 순서", "pintos,os,syscall",
     "halt, exit, write부터 만들고 나서 create, open, read, close, 마지막으로 fork, exec, wait 순서로 진행했다. "
     "유저 포인터 검증을 먼저 함수로 빼 두면 나머지 시스템 콜이 훨씬 쉬워진다."),
    ("fork 구현하다 막힌 부분", "pintos,os,syscall,fork",
     "부모의 intr_frame을 자식에게 넘겨야 하는데 syscall_handler의 f를 그대로 넘기면 안 되고 복사본을 써야 한다. "
     "자식이 페이지 테이블 복제를 끝낼 때까지 부모가 세마포어로 기다리게 해서 해결했다."),
    ("Demand paging과 lazy loading", "pintos,os,vm",
     "실행 파일을 처음부터 다 읽지 않고 supplemental page table에 정보만 적어 둔 뒤, page fault가 나면 그때 읽어 온다. "
     "uninit 페이지가 첫 fault에서 anon이나 file 페이지로 바뀌는 흐름을 그림으로 그려 보니 이해가 됐다."),
    ("Swap in/out 구현 메모", "pintos,os,vm,swap",
     "프레임이 부족하면 clock 알고리즘으로 희생 프레임을 고르고, anon 페이지는 swap disk에, file 페이지는 파일에 다시 쓴다. "
     "swap slot은 bitmap으로 관리했다."),
    ("malloc lab implicit free list 후기", "c,malloc,memory",
     "header와 footer에 크기와 할당 비트를 넣고 first fit으로 찾았다. coalescing 네 가지 경우를 빠뜨리지 않는 게 중요하다. "
     "점수는 낮았지만 구조를 이해하기엔 implicit 방식이 제일 좋았다."),
    ("explicit free list로 바꾸니 점수가 올랐다", "c,malloc,memory",
     "free 블록 안에 prev, next 포인터를 넣어 free 블록끼리만 연결했다. LIFO로 넣으니 처리량이 크게 올랐다. "
     "다음엔 segregated list를 시도해 볼 생각이다."),
    ("Segregated free list 정리", "c,malloc,memory",
     "크기 클래스별로 free list를 따로 두면 탐색 범위가 줄어든다. 2의 거듭제곱으로 클래스를 나누고, "
     "realloc은 다음 블록이 비어 있으면 합쳐서 제자리 확장하도록 최적화했다."),
    ("레드블랙트리 삽입 케이스 정리", "algorithm,rbtree,c",
     "삽입 후 부모가 빨강이면 삼촌 색에 따라 recoloring 또는 회전을 한다. 삼촌이 빨강이면 색만 바꾸고 위로 올라가고, "
     "검정이면 꺾인 모양을 먼저 펴고 나서 회전한다."),
    ("레드블랙트리 삭제가 어려운 이유", "algorithm,rbtree,c",
     "검정 노드를 지우면 black height가 깨져서 extra black을 처리해야 한다. 형제 노드의 색과 조카 색으로 네 가지 경우를 나눈다. "
     "sentinel nil 노드를 쓰면 경계 처리가 단순해진다."),
    ("BFS와 DFS 언제 쓰나", "algorithm,graph",
     "최단 거리(가중치 없음)는 BFS, 모든 경우 탐색이나 사이클 판별은 DFS가 편하다. 파이썬에서 DFS를 재귀로 짜면 "
     "recursion limit에 걸리니 sys.setrecursionlimit이나 스택을 쓰자."),
    ("다익스트라 우선순위 큐 구현", "algorithm,graph,shortest-path",
     "heapq에 (거리, 노드)를 넣고, 꺼낸 거리가 기록된 거리보다 크면 건너뛴다. 음수 간선이 있으면 벨만-포드를 써야 한다."),
    ("동적 프로그래밍 접근법", "algorithm,dp",
     "점화식을 먼저 말로 정의하고, 작은 문제부터 표를 채운다. 배낭 문제는 무게를 뒤에서부터 돌면 1차원 배열로 줄일 수 있다."),
    ("CSAPP 3장 어셈블리 읽는 법", "csapp,assembly",
     "레지스터 역할(rdi, rsi는 인자, rax는 반환값)부터 외우면 읽기가 쉬워진다. 스택 프레임이 call과 ret에서 어떻게 바뀌는지 "
     "gdb로 한 줄씩 따라가 보면 좋다."),
    ("가상 메모리와 페이지 테이블", "csapp,os,vm",
     "가상 주소를 VPN과 offset으로 나누고 페이지 테이블에서 PPN을 찾는다. TLB는 이 변환 결과를 캐싱한다. "
     "x86-64는 4단계 페이지 테이블을 쓴다."),
    ("Tiny 웹서버 만들기", "network,web-server,c",
     "소켓을 열고 accept 한 뒤 요청 라인을 파싱해서 정적 파일이면 파일을 읽어 보내고, 동적이면 fork 후 CGI 프로그램을 실행한다. "
     "HTTP 헤더 끝의 빈 줄을 꼭 보내야 브라우저가 응답을 받는다."),
    ("프록시 서버에 캐시 붙이기", "network,proxy,cache",
     "요청 URL을 키로 응답을 저장하고, 크기 제한을 넘으면 LRU로 지운다. 여러 스레드가 캐시를 읽고 쓰니 readers-writers lock이 필요했다."),
    ("동시성: 스레드 vs I/O 멀티플렉싱", "network,concurrency",
     "스레드 방식은 코드가 직관적이지만 공유 자원 동기화가 필요하다. select/epoll 기반은 상태 머신으로 짜야 해서 복잡하지만 연결이 많을 때 효율적이다."),
    ("Flask로 REST API 만들기", "python,flask,web",
     "라우트에서 request.get_json()으로 받고 jsonify로 돌려준다. 입력 검증 실패는 400, 없는 리소스는 404를 주는 습관을 들이자."),
    ("SQLite로 시작하는 이유", "database,sqlite",
     "설치가 필요 없고 파일 하나로 끝나서 과제나 프로토타입에 좋다. 동시 쓰기가 많아지면 PostgreSQL로 옮기면 된다. "
     "외래 키는 PRAGMA foreign_keys = ON을 켜야 동작한다."),
    ("SQL 인덱스는 언제 거나", "database,sql,index",
     "WHERE, JOIN, ORDER BY에 자주 쓰이는 컬럼에 건다. 인덱스는 읽기를 빠르게 하지만 쓰기마다 갱신 비용이 든다. EXPLAIN으로 실제로 쓰이는지 확인하자."),
    ("RAG가 뭔지 한 문단으로", "ai,rag,llm",
     "질문과 관련된 문서를 먼저 검색해서 프롬프트에 넣고, LLM이 그 문서를 근거로 답하게 하는 방식이다. "
     "모델을 다시 학습시키지 않고도 최신 정보나 내부 문서로 답할 수 있고, 출처를 보여 줄 수 있다."),
    ("임베딩과 코사인 유사도", "ai,embedding,rag",
     "문장을 숫자 벡터로 바꾸면 의미가 비슷한 문장끼리 벡터 방향이 비슷해진다. 두 벡터의 코사인 유사도로 가까운 문서를 찾는다. "
     "벡터가 정규화돼 있으면 내적만으로 계산할 수 있다."),
    ("chunk 크기는 어떻게 정하나", "ai,rag,chunking",
     "너무 크면 관련 없는 내용이 섞이고, 너무 작으면 문맥이 잘린다. 보통 수백 자 단위로 자르고 앞뒤를 조금 겹치게(overlap) 해서 문장이 끊기는 걸 줄인다."),
    ("MCP는 왜 나왔나", "ai,mcp,tool",
     "LLM 앱마다 도구 연결 방식을 따로 만들던 걸 표준 프로토콜로 맞춘 것이다. 서버가 tool 목록과 입력 스키마를 알려 주면 클라이언트가 그걸 호출한다."),
    ("에이전트 무한 루프 막기", "ai,agent",
     "최대 반복 횟수를 두고, 같은 tool을 같은 인자로 연속 호출하면 멈추게 한다. 실패한 이유를 다음 프롬프트에 넣어 주면 다른 방법을 시도한다."),
    ("Git 브랜치 전략 간단 정리", "git,collaboration",
     "main은 항상 배포 가능한 상태로 두고, 기능마다 브랜치를 따서 PR로 합친다. 커밋 메시지는 feat, fix, docs 같은 접두어를 쓰면 이력이 읽기 쉽다."),
    ("정글 생활 회고: 잠과 체력", "retrospective,life",
     "밤샘이 이어지면 다음 날 디버깅 효율이 확 떨어졌다. 6시간은 자고, 막히면 30분 산책하고 오는 게 오히려 빨랐다."),
    # 31~33: 300자를 넘는 긴 글. 여러 chunk로 나뉘어 Recursive chunking과 overlap이 실제로 쓰인다
    ("Pintos Project 2 유저 프로그램 전체 회고", "pintos,os,syscall",
     "Project 2는 유저 프로그램을 실행하고 시스템 콜로 커널 기능을 쓰게 만드는 단계다. "
     "2주 동안 막혔던 부분을 순서대로 정리해 둔다.\n\n"
     "먼저 argument passing. 명령줄을 공백으로 잘라서 문자열들을 유저 스택 맨 위부터 역순으로 쌓고, "
     "스택 포인터를 8바이트 경계로 정렬한 다음 argv[argc] 자리에 NULL, 그 아래로 각 문자열 주소를 넣는다. "
     "마지막에 가짜 return address 0을 넣고, rdi에 argc, rsi에 argv 시작 주소를 넣어 주면 main이 인자를 받는다. "
     "hex_dump로 스택을 찍어 보면서 맞췄다.\n\n"
     "유저 포인터 검증은 시스템 콜마다 들어간다. 주소가 NULL이거나 커널 영역(is_user_vaddr 실패)이거나 "
     "pml4_get_page로 매핑이 안 되어 있으면 exit(-1)로 프로세스를 끝낸다. 버퍼는 시작 주소만 보지 말고 끝 주소까지 확인해야 한다.\n\n"
     "파일 디스크립터는 스레드마다 fd 테이블 배열을 두고 0, 1은 표준 입출력으로 비워 둔다. "
     "open은 2번부터 빈 칸을 찾아 file 포인터를 넣고, close는 그 칸을 NULL로 돌린다. 파일 시스템 접근은 전역 lock 하나로 감쌌다.\n\n"
     "wait와 exit status가 가장 오래 걸렸다. 부모가 자식 목록을 들고 있고, 자식은 종료할 때 status를 적은 뒤 "
     "wait_sema를 올려 부모를 깨운다. 그런데 부모가 status를 읽기 전에 자식 구조체가 해제되면 안 되므로, "
     "자식은 exit_sema에서 부모가 다 읽을 때까지 기다렸다가 사라진다.\n\n"
     "마지막으로 실행 중인 파일에 쓰기를 막는 rox 테스트는 load에서 file_deny_write를 걸고, "
     "프로세스가 끝날 때 파일을 닫으면서 풀리게 해서 통과했다."),
    ("B-Tree와 B+Tree로 보는 DB 인덱스 구조", "database,index,btree",
     "인덱스가 왜 빠른지 궁금해서 B-Tree부터 다시 공부했다. 핵심은 디스크는 바이트가 아니라 블록(페이지) 단위로 읽는다는 점이다.\n\n"
     "B-Tree는 노드 하나에 키를 수백 개씩 넣어서 트리 높이를 낮게 유지한다. 노드 하나가 디스크 페이지 하나에 맞도록 차수를 정하면, "
     "수백만 건이어도 3~4번의 페이지 읽기로 원하는 키에 도착한다. 이진 탐색 트리처럼 노드마다 키가 하나면 높이가 너무 높아서 디스크 읽기가 많아진다.\n\n"
     "대부분의 DB가 쓰는 건 B+Tree다. 실제 데이터(또는 행 위치)는 리프 노드에만 두고, 내부 노드에는 길 안내용 키만 둔다. "
     "그래서 내부 노드에 키를 더 많이 담을 수 있고, 리프 노드끼리 연결 리스트로 이어져 있어서 범위 검색(BETWEEN, ORDER BY)은 "
     "시작 리프 하나만 찾은 뒤 옆으로 쭉 읽으면 된다.\n\n"
     "복합 인덱스 (a, b)는 a로 먼저 정렬하고 a가 같을 때 b로 정렬한 구조다. 그래서 WHERE a = ? 나 a = ? AND b = ? 에는 쓰이지만 "
     "b만 조건으로 주면 쓰이지 않는다(leftmost prefix 규칙). 컬럼 순서는 등호 조건에 쓰이는 컬럼, 카디널리티가 높은 컬럼을 앞에 두는 편이 좋다.\n\n"
     "카디널리티가 낮은 컬럼(성별, 삭제 여부 같은 것)에만 인덱스를 걸면 결국 많은 행을 읽어야 해서 옵티마이저가 풀 스캔을 고르기도 한다."),
    ("세마포어, 락, 컨디션 변수 한 번에 정리", "os,synchronization,concurrency",
     "Pintos threads 과제에서 동기화 도구 세 가지를 다 써 보면서 헷갈렸던 차이를 정리했다.\n\n"
     "세마포어는 0 이상의 정수 값과 대기 리스트다. down(P)은 값이 0이면 잠들고 아니면 1 줄이고, up(V)은 1 늘리면서 "
     "기다리는 스레드 하나를 깨운다. 초기값을 0으로 두면 '어떤 일이 끝나면 알려 줘' 같은 신호용으로 쓸 수 있다.\n\n"
     "락은 초기값 1인 세마포어와 비슷하지만 소유자 개념이 있다. 락을 잡은 스레드만 풀 수 있고, "
     "그래서 priority donation처럼 '누가 들고 있는지'를 알아야 하는 기능은 락에서만 가능하다.\n\n"
     "컨디션 변수는 락과 함께 쓴다. cond_wait는 잡고 있던 락을 놓고 잠들었다가, 깨어나면 다시 락을 잡고 돌아온다. "
     "Pintos는 Mesa 방식이라 signal을 받은 시점과 실제로 실행되는 시점 사이에 다른 스레드가 조건을 바꿀 수 있다. "
     "그래서 조건 확인은 if가 아니라 while로 감싸서, 깨어난 뒤에도 조건을 다시 확인해야 한다.\n\n"
     "데드락은 상호 배제, 점유 대기, 비선점, 순환 대기 네 조건이 동시에 성립할 때 생긴다. "
     "실제로는 락을 항상 같은 순서로 잡는 규칙 하나로 순환 대기를 끊는 게 가장 간단했다."),
]

COMMENTS = [
    (2, "현우", "nested donation 8단계 제한 처음 알았어요."),
    (5, "지수", "저도 intr_frame 복사 안 해서 한참 헤맸습니다."),
    (8, "태균", "coalescing 케이스 그림 있으면 공유 부탁해요!"),
    (24, "서연", "출처를 보여 준다는 게 제일 큰 장점 같아요."),
    (26, "민성", "overlap은 보통 몇 자 정도 주세요?"),
]


def seed():
    init_db()
    with get_conn() as conn:
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM comments")
        conn.execute("DELETE FROM posts")
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('posts', 'comments', 'chunks')")
        for i, (title, tags, body) in enumerate(POSTS):
            conn.execute(
                "INSERT INTO posts (title, author, body, tags, created_at) "
                "VALUES (?, ?, ?, ?, datetime('now', 'localtime', ?))",
                (title, AUTHORS[i % len(AUTHORS)], body, tags, f"-{len(POSTS) - i} hours"),
            )
        conn.executemany("INSERT INTO comments (post_id, author, body) VALUES (?, ?, ?)", COMMENTS)
    print(f"게시글 {len(POSTS)}개, 댓글 {len(COMMENTS)}개를 넣었습니다.")


if __name__ == "__main__":
    seed()

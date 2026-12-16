# ai-board-rag-mcp-agent

게시글을 근거로 답하는 AI 게시판 도우미 (RAG · MCP · Agent 실습)

크래프톤 정글 13기 팀 **pretty-apple**의 1주 과제 레포입니다. 작은 게시판 웹앱 위에 RAG, MCP, Agent를 붙여서
게시글 데이터가 AI 검색, 도구 호출, 에이전트 판단에 어떻게 쓰이는지 직접 구현해 봅니다. 개인 프로젝트이고, 팀원마다 자기 버전을 만듭니다.

- 일정 관리: [GitHub Projects 보드](https://github.com/orgs/pretty-apple/projects/1)

## 구현 현황

| 영역 | 내용 | 상태 |
|---|---|---|
| 게시판 | 목록 · 상세(댓글, AI 요약) · 작성 · **수정 · 삭제** · AI 도우미, seed 글 33개 (긴 글 3개 포함) | ✅ |
| API | 아래 [API](#api) 표 | ✅ |
| RAG | 글 → 문서 → Recursive chunk → embedding → top-k 검색 → 출처 번호 답변, 근거 부족 시 LLM 호출 없이 안내 | ✅ |
| MCP | tool 4개, 입력값 검증 · 공통 오류 응답 · 호출 로그(`tool_logs`), stdio MCP 서버 | ✅ |
| Agent | 요청 유형 5가지 분류 · 최대 6회 반복 · 같은 인자 반복 차단 · tool당 3회 한도 · 실패 이유 반영 · 사용한 tool · 실행 로그(`agent_runs`) | ✅ |
| 통합 시나리오 | 글쓰기 "AI로 점검" → 중복 판단, 관련 글, 개선 제목, 추천 태그, 사용한 tool, 실행 로그 | ✅ |

## 실행 방법

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

cp .env.example .env          # .env에 OPENAI_API_KEY 입력 (.env는 git에 안 올라감)
.venv/bin/python seed.py      # board.db 생성 + 게시글 33개 (주의: 기존 글을 모두 지우고 다시 넣음)
.venv/bin/python -m rag.build_index   # 게시글 임베딩 (키 필요)

.venv/bin/python -m flask --app app run --port 5001 --debug
```

http://127.0.0.1:5001 에서 확인합니다. macOS는 5000번을 AirPlay가 쓰는 경우가 많아 5001을 씁니다.

- 키 없이도 게시판(목록·상세·작성·수정·삭제·댓글)은 동작하고, AI 기능은 "OPENAI_API_KEY가 없습니다"라고 안내합니다.
- `.env`를 바꾸면 서버를 다시 켜야 합니다.
- 실제 키는 `.env`에만 넣습니다. `.env.example`은 git에 올라가는 견본입니다.

## 화면

| 화면 | 주소 | 기능 |
|---|---|---|
| 목록 | `/` | 제목 · 댓글 수 · 작성자 · 태그 · 작성일 |
| 상세 | `/posts/<id>` | 본문, 댓글 작성, **AI 요약**, 수정 · 삭제 |
| 작성 / 수정 | `/write`, `/posts/<id>/edit` | 글 저장, **AI로 점검** (통합 시나리오) |
| AI 도우미 | `/assistant` | 에이전트에게 요청 → 요청 유형 분류, 답변, 참고 게시글, 사용한 tool, 실행 로그 (예시 버튼으로 유형별 시연) |

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/posts` | 글 목록 (댓글 수 포함) |
| POST | `/api/posts` | 글 작성 `{author, title, body, tags}` |
| GET | `/api/posts/<id>` | 글 상세 + 댓글 |
| PUT | `/api/posts/<id>` | 글 수정 (다시 임베딩) |
| DELETE | `/api/posts/<id>` | 글 삭제 (댓글 · chunk도 삭제) |
| POST | `/api/posts/<id>/comments` | 댓글 작성 `{author, body}` |
| POST | `/api/posts/<id>/summary` | AI 요약 (3줄 + 댓글 반응) |
| POST | `/api/rag/ask` | RAG 질의응답 `{question}` → `{answer, grounded, sources}` |
| POST | `/api/agent/run` | 에이전트 `{request}` 또는 `{title, body, tags, editing_post_id?}` → `{type, label, result, tools_used, stopped, log, run_id}` |

오류는 모두 `{"error": "메시지"}` 형식입니다. 입력 오류 400, 없는 글 404, 키 없음 503, AI 호출 실패 502.

## 구조

```
app.py               Flask 앱: 페이지 라우트와 API
db.py                SQLite 연결과 스키마 (posts, comments, chunks, tool_logs, agent_runs)
seed.py              게시글 33개(31~33은 여러 chunk로 나뉘는 긴 글) · 댓글 5개
rag/
  llm.py             OpenAI 연결 (chat, chat_with_tools, embed), temperature 0 · timeout 30초
  documents.py       글 → 문서 → Recursive chunk → 임베딩 저장
  build_index.py     전체 글 임베딩: python -m rag.build_index
  search.py          코사인 유사도 top-k, 글 단위 순위
  answer.py          RAG 질의응답 (근거 확인, 출처 번호)
  eval.py            top-k · MIN_SCORE 평가: python -m rag.eval
mcp_tools/
  tools.py           tool 4개, 입력 검증, 오류 응답, 호출 로그 (call_tool이 유일한 입구)
  server.py          stdio MCP 서버: python -m mcp_tools.server
agent/
  agent.py           요청 분류 → tool 호출 반복 → 최종 제안
templates/, static/  화면 (HTML, CSS, JS)
```

데이터는 프로젝트 폴더의 `board.db`(SQLite, git 제외)에 저장됩니다.

## RAG

1. **문서화**: 글 하나를 `제목 / 작성자 / 태그 / 본문 / 댓글` 텍스트 하나로 만듭니다.
2. **Chunking (Recursive)**: 문단 → 줄 → 문장 → 단어 → 글자 순으로, 300자를 넘는 조각만 더 작게 나누고 다시 300자까지 이어 붙입니다.
   앞 chunk 끝 15%(최대 45자)를 단어 단위로 다음 chunk 앞에 겹칩니다.
3. **임베딩**: `text-embedding-3-small`, `chunks` 테이블에 JSON으로 저장. 글 작성 · 수정 · 댓글 작성 시 해당 글만 다시 임베딩합니다.
4. **검색**: 질문과 코사인 유사도 상위 `TOP_K = 5`개 중 `MIN_SCORE = 0.32` 이상만 근거로 씁니다.
   남는 게 없으면 LLM을 부르지 않고 "근거를 찾지 못했습니다"라고 답합니다.
5. **답변**: 근거에 `[1]`, `[2]` 번호를 붙여 프롬프트에 넣고, 문장마다 출처 번호를 달게 합니다.

`TOP_K`와 `MIN_SCORE`는 `python -m rag.eval` 결과로 정했습니다 (정답 라벨 질문 25개 중 7개는 긴 글 뒷부분 문단에만 답이 있음 + 근거 없는 질문 5개).

| k | 1 | 2 | 3 | 5 | 8 |
|---|---|---|---|---|---|
| 정답 글 포함 | 88% | 92% | 96% | **96%** | 96% |

- k=3부터 더 늘려도 오르지 않습니다. 긴 글은 chunk 여러 개가 한꺼번에 뽑히기도 해서 여유를 두고 5로 둡니다.
- 정답 글 최저 점수 0.329, 근거 없는 질문 최고 점수 0.309라 `MIN_SCORE = 0.32`면 근거 없는 질문 5개를 모두 막고 정답은 하나도 놓치지 않습니다.

글이 늘어나면 `rag.eval`을 다시 돌려 조정합니다.

## MCP tool

| tool | 설명 |
|---|---|
| `search_posts(query, limit)` | 제목 · 태그 · 본문 키워드 점수순 검색 |
| `find_similar_posts(text, limit)` | 임베딩 유사도로 뜻이 비슷한 글 + 유사도 + 본문 앞부분 (중복 판단용) |
| `get_post(post_id)` | 본문 + 댓글 |
| `recommend_tags(title, body, limit)` | 게시판에서 쓰는 태그 중 추천 + 이유 |

- 성공 `{"ok": true, "result": ...}` / 실패 `{"ok": false, "error": {"code", "message"}}`
  (`unknown_tool`, `invalid_input`, `not_found`, `unavailable`, `internal`)
- 모든 호출(성공 · 실패)을 `tool_logs`에 기록합니다: tool, 인자, 성공 여부, 오류, 소요 시간.

MCP 클라이언트(예: Claude Desktop)에 연결하는 설정 예시:

```json
{
  "mcpServers": {
    "board-ai": {
      "command": "/절대경로/ai-board-rag-mcp-agent/.venv/bin/python",
      "args": ["-m", "mcp_tools.server"],
      "cwd": "/절대경로/ai-board-rag-mcp-agent"
    }
  }
}
```

## Agent

| 요청 유형 | 분류 기준 (규칙) | 쓸 수 있는 tool |
|---|---|---|
| 글 점검 | 작성 중인 글이 옴, 또는 "점검/검토/중복" | 유사 글, 검색, 상세, 태그 추천 |
| 태그 추천 | "태그" | 태그 추천, 검색 |
| 특정 글 질문 | "3번 글" 등 글 번호 | 상세, 검색 |
| 글 찾기 | "찾아/검색/관련 글" | 검색, 유사 글, 상세 |
| 게시글 기반 질문 | 나머지 | 검색, 상세 |

- 모델이 OpenAI function calling으로 tool을 고르고, 실행은 `call_tool`을 거칩니다 (검증 · 로그 동일 적용).
- 글 점검은 매번 같은 입력으로 부르는 `find_similar_posts` · `recommend_tags`를 모델에게 묻기 전에 코드에서 먼저 실행해 결과를 넘깁니다.
  어느 글을 자세히 읽을지(`get_post`), 키워드 검색을 더 할지는 모델이 고릅니다. 서로 기대지 않는 tool은 한 번에 함께 부르게 합니다.
  (실측: 글 점검 5개 × 2회, 평균 7.6초 → 6.8초, LLM 호출 3.4 → 2.4번, 중복 판단 결과는 10/10 그대로)
- 최대 6회 반복 후에는 tool 없이 지금까지 정보로 답하게 합니다. 유형별 요청 15개를 2번씩 돌려 보니 LLM 호출은 2~5번(최대: 글 수정 점검)이어서 여유 1을 둔 값입니다 (선실행 적용 전 기준이라 지금은 더 적게 씁니다).
- 같은 tool을 같은 인자로 다시 부르거나, tool 하나를 3번 넘게 부르거나, 유형에 허용되지 않은 tool을 부르면 실행하지 않고 이유를 모델에게 알립니다.
- tool 실패 메시지(예: "999번 게시글이 없습니다")를 모델에게 그대로 돌려줘 다른 방법을 시도하게 합니다.
- 중복 판단은 유사도만 보지 않습니다. 같은 주제의 다른 글도 0.6 가까이 나오고, 표현이 다른 중복은 0.4대도 나와서,
  상위 후보 3개의 본문을 비교하고 가장 비슷한 글은 전체를 읽은 뒤 판단합니다.
- 글 수정 화면에서 점검하면(`editing_post_id`) 원래 글을 tool 결과와 최종 결과에서 코드로 빼서, 자기 자신을 중복으로 잡지 않습니다.
- 실행마다 `agent_runs`에 입력, 분류, 사용한 tool, 단계별 로그, 결과를 저장합니다.

## 테스트

OpenAI 키 없이 돌아갑니다 (가짜 임베딩 · 가짜 모델, 메모리 또는 임시 DB 사용).

```bash
for t in test_app rag.test_documents rag.test_answer mcp_tools.test_tools agent.test_agent; do
  .venv/bin/python -m $t
done
```

## 과제 안내

1. 이 레포를 **Fork** 합니다.
2. 내 포크에서 자유롭게 작업합니다.
3. 제출할 때는 원본 레포에 **내 이름 브랜치**로 Pull Request를 보냅니다 (`main`에는 직접 올리지 않습니다).

| 날짜 | 목표 |
|---|---|
| Day 1 | 게시판 웹앱 기본 구현 (목록, 상세, 작성, 댓글) |
| Day 2 | LLM API 연결, 게시글을 RAG 문서로 변환 |
| Day 3 | RAG 질의응답 (출처 있는 답변) |
| Day 4 | MCP tool 3개 이상 |
| Day 5 | Agent와 통합 시나리오 |

## 팀원 결과물

| 팀원 | 브랜치 | 한 줄 소개 |
|---|---|---|
| 김민성 | `minseong` | 내 학습 글을 근거로 답하는 AI 프로필 사이트 |

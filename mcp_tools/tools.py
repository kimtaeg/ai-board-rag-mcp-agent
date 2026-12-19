"""게시판 tool 3개: 입력 검증, 공통 오류 응답, 호출 로그(tool_logs 테이블).

call_tool(name, args)가 유일한 입구다. MCP 서버(server.py)와 Day 5 에이전트가 모두 이걸 부른다.
반환 형식
  성공: {"ok": True, "result": ...}
  실패: {"ok": False, "error": {"code": "unknown_tool" | "invalid_input" | "not_found" | "unavailable" | "internal", "message": str}}
"""
import json
import re
import time
from collections import Counter

from db import get_conn
from rag.llm import LLMNotConfigured, embed
from rag.search import rank_posts


class ToolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------- tool 구현 ----------

def _words(text):
    return [w for w in re.split(r"[\s,.?!·/()\[\]]+", text.lower()) if len(w) >= 2]


def search_posts(conn, query, limit):
    """제목·태그·본문에 검색어가 들어 있는 글을 점수순으로."""
    # shortcut: 글 전체를 파이썬에서 훑는 키워드 검색, 글이 많아지면 SQLite FTS5나 RAG 검색으로 교체
    words = _words(query) or [query.lower()]
    hits = []
    for p in conn.execute("SELECT id, title, tags, body FROM posts"):
        title, tags, body = p["title"].lower(), p["tags"].lower(), p["body"].lower()
        score = sum(2 * (w in title) + 2 * (w in tags) + (w in body) for w in words)
        if score:
            hits.append({"id": p["id"], "title": p["title"], "tags": [t for t in p["tags"].split(",") if t],
                         "score": score, "snippet": p["body"][:100]})
    hits.sort(key=lambda h: (-h["score"], -h["id"]))
    return hits[:limit]


def find_similar_posts(conn, text, limit):
    """임베딩 유사도로 뜻이 비슷한 글을 찾는다. 단어가 달라도 같은 주제면 찾는다(중복 판단용)."""
    if conn.execute("SELECT 1 FROM chunks WHERE embedding IS NOT NULL LIMIT 1").fetchone() is None:
        raise ToolError("unavailable", "임베딩된 글이 없습니다. python -m rag.build_index를 먼저 실행하세요. search_posts를 대신 쓰세요.")
    try:
        vec = embed([text])[0]
    except LLMNotConfigured as e:
        raise ToolError("unavailable", f"{e} search_posts를 대신 쓰세요.")
    posts = {r["id"]: r for r in conn.execute("SELECT id, tags, body FROM posts")}
    # 본문 앞부분을 같이 줘서, 모델이 get_post 없이도 후보끼리 내용을 비교할 수 있게 한다
    return [{"id": pid, "title": title, "tags": [t for t in posts[pid]["tags"].split(",") if t],
             "similarity": round(score, 3), "snippet": posts[pid]["body"][:150]}
            for pid, title, score in rank_posts(conn, vec)[:limit] if pid in posts]


def get_post(conn, post_id):
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        raise ToolError("not_found", f"{post_id}번 게시글이 없습니다.")
    comments = conn.execute(
        "SELECT author, body, created_at FROM comments WHERE post_id = ? ORDER BY id", (post_id,)
    ).fetchall()
    result = dict(post)
    result["tags"] = [t for t in post["tags"].split(",") if t]
    result["comments"] = [dict(c) for c in comments]
    return result


def recommend_tags(conn, title, body, limit):
    """게시판에서 이미 쓰는 태그 중에서 고른다: 글에 직접 나오는 태그 + 비슷한 글들이 쓰는 태그."""
    text = f"{title} {body}".lower()
    scores, reasons = Counter(), {}
    used = Counter(t for r in conn.execute("SELECT tags FROM posts") for t in r["tags"].split(",") if t)
    for tag in used:
        # 영문/숫자 경계로만 매칭: 'os'가 'pintos' 안에서 걸리지 않게, 'syscall에서'는 걸리게
        if re.search(rf"(?<![a-z0-9]){re.escape(tag.lower())}(?![a-z0-9])", text):
            scores[tag] += 3
            reasons[tag] = "글에 직접 나옴"
    for hit in search_posts(conn, text, 3):
        for tag in hit["tags"]:
            scores[tag] += 1
            reasons.setdefault(tag, f"비슷한 글 '{hit['title']}'의 태그")
    ranked = sorted(scores, key=lambda t: (-scores[t], -used[t], t))
    return [{"tag": t, "reason": reasons[t]} for t in ranked[:limit]]


# ---------- 등록 정보 (입력 스키마) ----------

TOOLS = {
    "search_posts": {
        "description": "검색어로 게시글을 찾는다. 제목·태그·본문 키워드 일치 점수순.",
        "params": {
            "query": {"type": "string", "required": True, "max_length": 200, "description": "검색어"},
            "limit": {"type": "integer", "default": 5, "min": 1, "max": 20, "description": "최대 개수"},
        },
        "fn": search_posts,
    },
    "find_similar_posts": {
        "description": "제목과 본문을 주면 임베딩 유사도(0~1)로 뜻이 비슷한 글을 찾는다. 단어가 달라도 같은 주제면 찾는다. 중복 판단에 쓴다.",
        "params": {
            "text": {"type": "string", "required": True, "max_length": 5000, "description": "비교할 글 (제목 + 본문)"},
            "limit": {"type": "integer", "default": 5, "min": 1, "max": 20, "description": "최대 개수"},
        },
        "fn": find_similar_posts,
    },
    "get_post": {
        "description": "게시글 번호로 본문과 댓글을 가져온다.",
        "params": {
            "post_id": {"type": "integer", "required": True, "min": 1, "description": "게시글 번호"},
        },
        "fn": get_post,
    },
    "recommend_tags": {
        "description": "작성 중인 글의 제목과 본문을 보고 게시판에서 쓰는 태그 중 어울리는 것을 추천한다.",
        "params": {
            "title": {"type": "string", "required": True, "max_length": 100, "description": "글 제목"},
            "body": {"type": "string", "default": "", "max_length": 5000, "description": "글 본문"},
            "limit": {"type": "integer", "default": 5, "min": 1, "max": 10, "description": "최대 개수"},
        },
        "fn": recommend_tags,
    },
}


def openai_schemas(names):
    """TOOLS 정의를 OpenAI function calling 형식으로 바꾼다 (에이전트용)."""
    out = []
    for name in names:
        spec = TOOLS[name]
        props = {
            p: {"type": r["type"], "description": r["description"]}
            for p, r in spec["params"].items()
        }
        required = [p for p, r in spec["params"].items() if r.get("required")]
        out.append({"type": "function", "function": {
            "name": name, "description": spec["description"],
            "parameters": {"type": "object", "properties": props, "required": required},
        }})
    return out


def validate(spec, args):
    if not isinstance(args, dict):
        raise ToolError("invalid_input", "인자는 객체(JSON object)여야 합니다.")
    unknown = set(args) - set(spec["params"])
    if unknown:
        raise ToolError("invalid_input", f"알 수 없는 인자: {', '.join(sorted(unknown))}")
    clean = {}
    for name, rule in spec["params"].items():
        if name not in args or args[name] is None:
            if rule.get("required"):
                raise ToolError("invalid_input", f"{name}은(는) 필수입니다.")
            clean[name] = rule["default"]
            continue
        value = args[name]
        if rule["type"] == "string":
            if not isinstance(value, str):
                raise ToolError("invalid_input", f"{name}은(는) 문자열이어야 합니다.")
            value = value.strip()
            if rule.get("required") and not value:
                raise ToolError("invalid_input", f"{name}이(가) 비어 있습니다.")
            if len(value) > rule["max_length"]:
                raise ToolError("invalid_input", f"{name}은(는) {rule['max_length']}자 이하여야 합니다.")
        else:  # integer
            if isinstance(value, bool) or not isinstance(value, int):
                raise ToolError("invalid_input", f"{name}은(는) 정수여야 합니다.")
            if not rule["min"] <= value <= rule.get("max", value):
                allowed = f"{rule['min']}~{rule['max']} 사이" if "max" in rule else f"{rule['min']} 이상"
                raise ToolError("invalid_input", f"{name}은(는) {allowed}여야 합니다.")
        clean[name] = value
    return clean


def call_tool(name, args, conn=None):
    """tool 하나를 실행하고 결과와 상관없이 tool_logs에 기록한다."""
    own_conn = conn is None
    conn = conn or get_conn()
    start = time.monotonic()
    try:
        spec = TOOLS.get(name)
        if spec is None:
            raise ToolError("unknown_tool", f"없는 tool입니다: {name} (가능: {', '.join(TOOLS)})")
        response = {"ok": True, "result": spec["fn"](conn, **validate(spec, args))}
    except ToolError as e:
        response = {"ok": False, "error": {"code": e.code, "message": e.message}}
    except Exception as e:  # tool 내부 버그도 호출자에게는 같은 형식으로
        response = {"ok": False, "error": {"code": "internal", "message": f"{type(e).__name__}: {e}"}}
    try:
        conn.execute(
            "INSERT INTO tool_logs (tool, args, ok, error, duration_ms) VALUES (?, ?, ?, ?, ?)",
            (name, json.dumps(args, ensure_ascii=False, default=str), response["ok"],
             None if response["ok"] else response["error"]["message"],
             round((time.monotonic() - start) * 1000)),
        )
        conn.commit()
    finally:
        if own_conn:
            conn.close()
    return response

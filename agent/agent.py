"""게시판 에이전트: 요청 분류 -> tool 호출 반복 -> 최종 제안.

안전장치
- 최대 MAX_STEPS번까지만 LLM을 부른다. 넘으면 tool 없이 지금까지 정보로 답하게 한다.
- 같은 tool을 같은 인자로 다시 부르면 실행하지 않고, 이미 했다는 사실을 모델에게 알린다.
- tool 하나는 MAX_CALLS_PER_TOOL번까지만 실행한다.
- tool이 실패하면 오류 이유를 그대로 모델에게 돌려줘서 다른 방법을 시도하게 한다.
"""
import json
import re
import time

from mcp_tools.tools import call_tool, openai_schemas
from rag.llm import chat_with_tools

# 2026-12-14 실측(유형별 15개 요청 x 2회, temperature 0): LLM 호출 2~5번, 최대는 글 수정 점검 5번 -> 여유 1
MAX_STEPS = 6
MAX_CALLS_PER_TOOL = 3

# ---------- 요청 유형 분류 ----------

TYPES = {
    "post_check": {
        "label": "글 점검",
        "tools": ["find_similar_posts", "search_posts", "get_post", "recommend_tags"],
        "goal": (
            "작성 중인 글을 점검한다.\n"
            "1) find_similar_posts(제목+본문)로 뜻이 비슷한 글 후보를 찾는다. 실패하면 search_posts로 키워드 검색한다. "
            "작성 중인 글이 있으면 find_similar_posts와 recommend_tags는 이미 실행돼 결과가 대화에 있으니 다시 부르지 않는다.\n"
            "2) 유사도만으로 중복을 정하지 않는다. 같은 주제의 다른 내용도 0.6 가까이 나오고, 표현이 다른 중복은 0.4대도 나온다. "
            "상위 후보 3개의 snippet을 모두 비교하고(점수 1등이 정답이 아닐 수 있다), 가장 비슷한 후보는 get_post로 전체를 읽는다. "
            "다루는 문제와 해결 방법이 사실상 같을 때만 중복으로 판단한다. "
            "같은 과목·프로젝트(예: 둘 다 Pintos 스레드)라도 다루는 문제가 다르면(예: 스케줄링 vs priority donation) 중복이 아니라 관련 글이다.\n"
            "3) recommend_tags로 태그를 추천받는다.\n"
            "마지막에 아래 JSON으로만 답한다.\n"
            '{"duplicate": {"is_duplicate": bool, "post_id": int|null, "reason": str}, '
            '"related_posts": [{"id": int, "title": str, "reason": str}], '
            '"improved_title": str, "recommended_tags": [str], "summary": str}'
        ),
    },
    "tag_recommend": {
        "label": "태그 추천",
        "tools": ["recommend_tags", "search_posts"],
        "goal": 'recommend_tags로 태그를 추천받고 이유를 설명한다. 마지막에 {"answer": str, "recommended_tags": [str]} JSON으로만 답한다.',
    },
    "post_detail": {
        "label": "특정 글 질문",
        "tools": ["get_post", "search_posts"],
        "goal": 'get_post로 해당 글을 읽고 질문에 답한다. 마지막에 {"answer": str, "post_ids": [int]} JSON으로만 답한다.',
    },
    "search": {
        "label": "글 찾기",
        "tools": ["search_posts", "find_similar_posts", "get_post"],
        "goal": 'search_posts(키워드)나 find_similar_posts(의미)로 관련 글을 찾아 목록과 이유를 정리한다. 마지막에 {"answer": str, "post_ids": [int]} JSON으로만 답한다.',
    },
    "qa": {
        "label": "게시글 기반 질문",
        "tools": ["search_posts", "get_post"],
        "goal": (
            "게시글을 검색하고 읽어서 그 내용만 근거로 답한다. 근거가 없으면 없다고 말한다. "
            '마지막에 {"answer": str, "post_ids": [int]} JSON으로만 답한다.'
        ),
    },
}


def classify(request, title="", body=""):
    """규칙 기반 분류. 작성 중인 글(title/body)이 오면 무조건 글 점검."""
    if title.strip() or body.strip():
        return "post_check"
    text = request.lower()
    if re.search(r"점검|검토|중복", text):
        return "post_check"
    if "태그" in text:
        return "tag_recommend"
    if re.search(r"\d+\s*번\s*(글|게시글)?|글\s*번호", text):
        return "post_detail"
    if re.search(r"찾아|검색|관련\s*(글|게시글)|목록|있어\??$", text):
        return "search"
    return "qa"


# ---------- 실행 ----------

SYSTEM_PROMPT = """너는 게시판 도우미 에이전트다. 요청 유형: {label}
목표: {goal}
규칙
- 필요한 정보는 tool로 얻는다. 게시글에 없는 내용은 지어내지 않는다.
- tool이 실패하면 오류 메시지를 읽고 인자를 고치거나 다른 tool을 쓴다.
- 같은 tool을 같은 인자로 다시 부르지 않는다.
- 서로 결과에 기대지 않는 tool은 한 번의 응답에서 함께 호출한다 (예: 후보 글 여러 개를 get_post로 동시에).
- 충분히 알았으면 tool을 더 부르지 말고 바로 최종 JSON을 낸다."""


def build_user_message(request, title, body, tags, editing_post_id=None):
    parts = [f"요청: {request}"] if request else []
    if title or body:
        parts.append(f"작성 중인 글\n제목: {title}\n태그: {tags}\n본문:\n{body}")
    if editing_post_id:
        parts.append(f"이 글은 {editing_post_id}번 글을 수정하는 중이다. "
                     f"{editing_post_id}번은 자기 자신이므로 중복 · 관련 글에서 제외한다.")
    return "\n\n".join(parts)


def _short(result, limit=200):
    text = json.dumps(result, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


def parse_final(content):
    try:
        data = json.loads(content or "")
        return data if isinstance(data, dict) else {"answer": content}
    except json.JSONDecodeError:
        return {"answer": content or ""}


def drop_self(result, post_id):
    """수정 중인 글이 자기 자신을 중복/관련 글로 잡지 않게 최종 결과에서 뺀다 (프롬프트만으로는 안 지켜짐)."""
    dup = result.get("duplicate")
    if isinstance(dup, dict) and dup.get("post_id") == post_id:
        result["duplicate"] = {"is_duplicate": False, "post_id": None,
                               "reason": "비슷한 다른 글이 없습니다 (수정 중인 원래 글은 제외)."}
    if isinstance(result.get("related_posts"), list):
        result["related_posts"] = [p for p in result["related_posts"] if not (isinstance(p, dict) and p.get("id") == post_id)]
    return result


def run_agent(request="", title="", body="", tags="", editing_post_id=None, llm=chat_with_tools, tool_runner=call_tool):
    kind = classify(request, title, body)
    spec = TYPES[kind]
    schemas = openai_schemas(spec["tools"])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(label=spec["label"], goal=spec["goal"])},
        {"role": "user", "content": build_user_message(request, title, body, tags, editing_post_id)},
    ]
    log, tools_used, seen, counts = [], [], set(), {}
    start = time.monotonic()

    def record(step, event, **info):
        log.append({"step": step, "event": event, "ms": round((time.monotonic() - start) * 1000), **info})

    def execute(step, name, args, raw_args=None):
        """안전장치(검증 · 허용 tool · 반복 · 한도)를 거쳐 tool 하나를 실행하고 모델에게 줄 결과를 돌려준다."""
        key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if args is None:
            output = {"ok": False, "error": {"code": "invalid_input", "message": "인자가 올바른 JSON이 아닙니다."}}
            record(step, "tool_error", tool=name, args=raw_args, error=output["error"]["message"])
        elif name not in spec["tools"]:
            output = {"ok": False, "error": {"code": "not_allowed",
                                             "message": f"이 요청에서는 {name}을(를) 쓸 수 없습니다. 가능: {', '.join(spec['tools'])}"}}
            record(step, "blocked", tool=name, args=args, reason=output["error"]["message"])
        elif key in seen:
            output = {"ok": False, "error": {"code": "repeated",
                                             "message": "같은 인자로 이미 호출했습니다. 앞의 결과를 쓰거나 다른 방법을 쓰세요."}}
            record(step, "blocked", tool=name, args=args, reason="같은 인자로 반복 호출")
        elif counts.get(name, 0) >= MAX_CALLS_PER_TOOL:
            output = {"ok": False, "error": {"code": "limit",
                                             "message": f"{name}은(는) {MAX_CALLS_PER_TOOL}번까지만 쓸 수 있습니다. 지금 정보로 답하세요."}}
            record(step, "blocked", tool=name, args=args, reason=f"{name} 호출 한도 초과")
        else:
            seen.add(key)
            counts[name] = counts.get(name, 0) + 1
            if name not in tools_used:
                tools_used.append(name)
            output = tool_runner(name, args)
            if editing_post_id and output["ok"] and isinstance(output["result"], list):
                # 검색 결과에서 수정 중인 원래 글을 빼서 모델이 아예 못 보게 한다
                output["result"] = [h for h in output["result"] if h.get("id") != editing_post_id]
            if output["ok"]:
                record(step, "tool_call", tool=name, args=args, ok=True, result=_short(output["result"]))
            else:  # 실패 이유는 tool 메시지로 모델에게 그대로 전달된다
                record(step, "tool_call", tool=name, args=args, ok=False, error=output["error"]["message"])
        return output

    record(0, "classify", type=kind, label=spec["label"])
    if kind == "post_check" and (title.strip() or body.strip()):
        # 글 점검이면 항상 같은 입력으로 부르는 두 tool은 모델에게 묻지 않고 먼저 실행한다 (LLM 왕복 2번 절약).
        # 어느 글을 자세히 읽을지(get_post), 키워드 검색을 더 할지는 여전히 모델이 고른다.
        prefetch = [("find_similar_posts", {"text": f"{title}\n{body}".strip()}),
                    ("recommend_tags", {"title": title or body[:50], "body": body})]
        messages.append({"role": "assistant", "content": None, "tool_calls": [
            {"id": f"prefetch_{i}", "type": "function",
             "function": {"name": n, "arguments": json.dumps(a, ensure_ascii=False)}} for i, (n, a) in enumerate(prefetch)]})
        for i, (n, a) in enumerate(prefetch):
            messages.append({"role": "tool", "tool_call_id": f"prefetch_{i}",
                             "content": json.dumps(execute(0, n, a), ensure_ascii=False)})
    stopped = "final"
    for step in range(1, MAX_STEPS + 1):
        reply = llm(messages, schemas, json_mode=True)
        if not reply["tool_calls"]:
            record(step, "final")
            result = parse_final(reply["content"])
            break
        messages.append({
            "role": "assistant", "content": reply["content"],
            "tool_calls": [{"id": c["id"], "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"]}} for c in reply["tool_calls"]],
        })
        for call in reply["tool_calls"]:
            try:
                args = json.loads(call["arguments"] or "{}")
            except json.JSONDecodeError:
                args = None
            output = execute(step, call["name"], args, call["arguments"])
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(output, ensure_ascii=False)})
    else:
        # 최대 반복에 도달: tool 없이 지금까지 모은 정보로 최종 답을 강제한다
        stopped = "max_steps"
        messages.append({"role": "user", "content": "tool 호출 한도에 도달했다. 지금까지 정보만으로 최종 JSON을 내라."})
        reply = llm(messages, [], json_mode=True)
        record(MAX_STEPS + 1, "final", forced=True)
        result = parse_final(reply["content"])

    if editing_post_id:
        result = drop_self(result, editing_post_id)
    return {"type": kind, "label": spec["label"], "result": result, "tools_used": tools_used,
            "stopped": stopped, "log": log}

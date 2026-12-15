"""키 없이 돌아가는 확인: python -m agent.test_agent"""
import json
import sqlite3

import db
from agent.agent import MAX_CALLS_PER_TOOL, MAX_STEPS, classify, run_agent
from mcp_tools.tools import call_tool

# ---------- 분류 ----------
assert classify("", title="새 글") == "post_check"
assert classify("이 글 중복인지 점검해줘") == "post_check"
assert classify("pintos 글에 어울리는 태그 알려줘") == "tag_recommend"
assert classify("3번 글 요약해줘") == "post_detail"
assert classify("malloc 관련 글 찾아줘") == "search"
assert classify("priority donation이 왜 필요해?") == "qa"

# ---------- 가짜 DB / 가짜 모델 ----------
conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
conn.executescript(db.SCHEMA)
conn.executemany("INSERT INTO posts (title, author, body, tags) VALUES (?, 'a', ?, ?)", [
    ("Pintos 스레드 정리", "스케줄링과 lock", "pintos,os"),
    ("malloc 후기", "free list 구현", "c,malloc"),
])
runner = lambda name, args: call_tool(name, args, conn)


def call(name, i=0, **args):
    return {"id": f"c{name}{i}", "name": name, "arguments": json.dumps(args, ensure_ascii=False)}


def script(*replies):
    """정해진 순서로 답하는 가짜 모델. 받은 messages와 tools를 기록한다."""
    seen = []

    def llm(messages, tools, json_mode=False):
        seen.append({"messages": [dict(m) for m in messages], "tools": [t["function"]["name"] for t in tools]})
        r = replies[len(seen) - 1]
        return r if isinstance(r, dict) and "tool_calls" in r else {"content": json.dumps(r, ensure_ascii=False), "tool_calls": []}
    return llm, seen


def tools_msg(*calls):
    return {"content": None, "tool_calls": list(calls)}


FINAL = {"duplicate": {"is_duplicate": True, "post_id": 1, "reason": "같은 주제"},
         "related_posts": [{"id": 1, "title": "Pintos 스레드 정리", "reason": "주제 같음"}],
         "improved_title": "Pintos 스레드 스케줄링 정리", "recommended_tags": ["pintos", "os"], "summary": "중복 가능성 높음"}

# 1) 정상 흐름: 검색 -> 상세 -> 태그 -> 최종
llm, seen = script(
    tools_msg(call("search_posts", query="pintos 스레드")),
    tools_msg(call("get_post", post_id=1), call("recommend_tags", title="pintos 스레드")),
    FINAL,
)
r = run_agent(title="pintos 스레드", body="스케줄링", llm=llm, tool_runner=runner)
assert r["type"] == "post_check" and r["stopped"] == "final" and r["result"] == FINAL
assert r["tools_used"] == ["find_similar_posts", "recommend_tags", "search_posts", "get_post"]
assert [(e["step"], e.get("tool")) for e in r["log"]] == [
    (0, None), (0, "find_similar_posts"), (0, "recommend_tags"),  # 글 점검은 두 tool을 모델 호출 전에 먼저 실행
    (1, "search_posts"), (2, "get_post"), (2, "recommend_tags"), (3, None)]
assert [m["role"] for m in seen[0]["messages"]] == ["system", "user", "assistant", "tool", "tool"]  # 첫 호출부터 결과를 봄
assert json.loads(seen[0]["messages"][4]["content"])["ok"]  # 태그 추천 결과 (유사 글은 테스트 DB에 임베딩이 없어 실패해도 됨)
assert seen[0]["tools"] == ["find_similar_posts", "search_posts", "get_post", "recommend_tags"]  # 유형별 허용 tool만 보냄
tool_reply = json.loads(seen[1]["messages"][-1]["content"])
assert tool_reply["ok"] and tool_reply["result"][0]["id"] == 1  # 검색 결과가 모델에게 전달됨

# 2) 실패 이유 반영: 없는 글 -> 오류가 모델에게 전달 -> 다른 인자로 재시도
llm, seen = script(
    tools_msg(call("get_post", post_id=99)),
    tools_msg(call("get_post", 1, post_id=1)),
    {"answer": "1번 글은 스레드 정리", "post_ids": [1]},
)
r = run_agent("99번 글 알려줘", llm=llm, tool_runner=runner)
assert r["type"] == "post_detail"
fail = json.loads(seen[1]["messages"][-1]["content"])
assert not fail["ok"] and fail["error"]["code"] == "not_found"
assert r["log"][1]["ok"] is False and "없습니다" in r["log"][1]["error"] and r["log"][2]["ok"] is True

# 3) 같은 인자 반복 차단 + 허용 안 된 tool 차단
llm, seen = script(
    tools_msg(call("search_posts", query="malloc")),
    tools_msg(call("search_posts", 1, query="malloc"), call("recommend_tags", title="x")),
    {"answer": "malloc 후기", "post_ids": [2]},
)
r = run_agent("malloc 관련 글 찾아줘", llm=llm, tool_runner=runner)
blocked = [e for e in r["log"] if e["event"] == "blocked"]
assert [b["tool"] for b in blocked] == ["search_posts", "recommend_tags"], r["log"]
assert r["tools_used"] == ["search_posts"]
codes = [json.loads(m["content"])["error"]["code"] for m in seen[2]["messages"] if m["role"] == "tool" and not json.loads(m["content"])["ok"]]
assert codes == ["repeated", "not_allowed"]

# 4) tool당 호출 한도 + 최대 반복 -> 강제 최종
loop = [tools_msg(call("search_posts", i, query=f"q{i}")) for i in range(MAX_STEPS)]
llm, seen = script(*loop, {"answer": "모은 정보로 답함", "post_ids": []})
n_logs_before = conn.execute("SELECT COUNT(*) FROM tool_logs").fetchone()[0]
r = run_agent("뭐든 알려줘", llm=llm, tool_runner=runner)
assert r["stopped"] == "max_steps" and r["result"]["answer"] == "모은 정보로 답함"
assert sum(e["event"] == "tool_call" for e in r["log"]) == MAX_CALLS_PER_TOOL
assert sum(e["event"] == "blocked" for e in r["log"]) == MAX_STEPS - MAX_CALLS_PER_TOOL
assert seen[-1]["tools"] == [] and r["log"][-1]["forced"] is True
assert conn.execute("SELECT COUNT(*) FROM tool_logs").fetchone()[0] - n_logs_before == MAX_CALLS_PER_TOOL  # 차단된 건 실행 안 됨

# 수정 중인 글(1번): 검색 결과와 최종 결과에서 자기 자신을 뺀다
llm, seen = script(tools_msg(call("search_posts", query="pintos")), FINAL)
r = run_agent(title="pintos 스레드", body="b", editing_post_id=1, llm=llm, tool_runner=runner)
assert "1번은 자기 자신" in seen[0]["messages"][1]["content"]
assert [h["id"] for h in json.loads(seen[1]["messages"][-1]["content"])["result"]] == []  # 1번이 검색에서 빠짐
assert r["result"]["duplicate"]["is_duplicate"] is False and r["result"]["related_posts"] == []

# 5) 깨진 JSON 인자 / 최종 답이 JSON이 아님
llm, _ = script({"content": None, "tool_calls": [{"id": "x", "name": "search_posts", "arguments": "{oops"}]},
                {"content": "그냥 텍스트", "tool_calls": []})
r = run_agent("뭐든", llm=llm, tool_runner=runner)
assert r["log"][1]["event"] == "tool_error" and r["result"] == {"answer": "그냥 텍스트"}
print("ok")

"""키 없이 돌아가는 확인: python -m mcp_tools.test_tools"""
import sqlite3

import db
from mcp_tools.tools import call_tool

conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
conn.executescript(db.SCHEMA)
conn.executemany("INSERT INTO posts (title, author, body, tags) VALUES (?, 'a', ?, ?)", [
    ("Pintos 스레드 정리", "스케줄링과 lock", "pintos,os"),
    ("malloc 후기", "free list 구현", "c,malloc"),
    ("Pintos 시스템 콜", "fork 구현", "pintos,syscall"),
])
conn.execute("INSERT INTO comments (post_id, author, body) VALUES (1, 'b', '좋아요')")


def call(name, **args):
    return call_tool(name, args, conn)


def err(r):
    assert not r["ok"], r
    return r["error"]["code"]


# search_posts: 제목 일치가 본문보다 위, limit, 결과 없음
r = call("search_posts", query="pintos")
assert r["ok"] and [h["id"] for h in r["result"]] == [3, 1], r
assert len(call("search_posts", query="pintos", limit=1)["result"]) == 1
assert call("search_posts", query="없는단어")["result"] == []

# get_post: 댓글 포함, 없는 글
r = call("get_post", post_id=1)
assert r["result"]["title"] == "Pintos 스레드 정리" and r["result"]["comments"][0]["body"] == "좋아요"
assert r["result"]["tags"] == ["pintos", "os"]
assert err(call("get_post", post_id=99)) == "not_found"

# recommend_tags: 글에 나온 태그가 먼저, 비슷한 글 태그도 포함
r = call("recommend_tags", title="pintos fork가 안 돼요", body="syscall에서 막힘")
tags = [t["tag"] for t in r["result"]]
assert tags[:2] == ["pintos", "syscall"], r
assert call("recommend_tags", title="아무 관련 없는 글")["result"] == []

# 입력 검증
assert err(call("search_posts")) == "invalid_input"
assert err(call("search_posts", query="  ")) == "invalid_input"
assert err(call("search_posts", query="x", limit=0)) == "invalid_input"
assert err(call("search_posts", query="x", limit="3")) == "invalid_input"
assert err(call("get_post", post_id=True)) == "invalid_input"
assert err(call("get_post", post_id=1, extra=1)) == "invalid_input"
assert err(call_tool("search_posts", "x", conn)) == "invalid_input"
assert err(call("no_such_tool")) == "unknown_tool"

# 호출 로그: 성공/실패 모두 기록
logs = conn.execute("SELECT tool, ok, error FROM tool_logs ORDER BY id").fetchall()
n_calls = 15  # 위에서 부른 횟수
assert len(logs) == n_calls, len(logs)
assert logs[0]["tool"] == "search_posts" and logs[0]["ok"] == 1 and logs[0]["error"] is None
assert logs[-1]["tool"] == "no_such_tool" and logs[-1]["ok"] == 0 and "없는 tool" in logs[-1]["error"]
print("ok")

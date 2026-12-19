"""API 확인 (임시 DB, OpenAI 호출 없음): python -m test_app"""
import json
import os
import tempfile

os.environ["OPENAI_API_KEY"] = ""  # .env보다 우선: 테스트 중 실제 API를 부르지 않게
import db

db.DB_PATH = os.path.join(tempfile.mkdtemp(), "test.db")
import app as app_mod  # noqa: E402  (DB_PATH를 바꾼 뒤에 import)

c = app_mod.app.test_client()

# 작성 / 조회 / 검증
assert c.post("/api/posts", json={"author": "a", "title": ""}).status_code == 400
pid = c.post("/api/posts", json={"author": "a", "title": "t", "body": "b", "tags": "x, y, x"}).json["id"]
assert c.get(f"/api/posts/{pid}").json["tags"] == ["x", "y"]
assert c.post(f"/api/posts/{pid}/comments", json={"author": "b", "body": "c"}).status_code == 201

# 수정
r = c.put(f"/api/posts/{pid}", json={"author": "a2", "title": "t2", "body": "b2", "tags": "z"})
assert r.status_code == 200
p = c.get(f"/api/posts/{pid}").json
assert (p["author"], p["title"], p["body"], p["tags"]) == ("a2", "t2", "b2", ["z"]) and len(p["comments"]) == 1
assert c.put(f"/api/posts/{pid}", json={"author": "a", "title": "", "body": "b"}).status_code == 400
assert c.put("/api/posts/999", json={"author": "a", "title": "t", "body": "b"}).status_code == 404

# 삭제: 댓글과 chunk도 같이 지워짐
with db.get_conn() as conn:
    conn.execute("INSERT INTO chunks (post_id, chunk_index, text) VALUES (?, 0, 'x')", (pid,))
assert c.delete(f"/api/posts/{pid}").status_code == 200
assert c.get(f"/api/posts/{pid}").status_code == 404
assert c.delete(f"/api/posts/{pid}").status_code == 404
with db.get_conn() as conn:
    assert conn.execute("SELECT COUNT(*) FROM comments WHERE post_id = ?", (pid,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM chunks WHERE post_id = ?", (pid,)).fetchone()[0] == 0

# AI 요약: 없는 글 404, 키 없으면 503
assert c.post("/api/posts/999/summary").status_code == 404
pid = c.post("/api/posts", json={"author": "a", "title": "t", "body": "b"}).json["id"]
r = c.post(f"/api/posts/{pid}/summary")
assert r.status_code == 503 and "OPENAI_API_KEY" in r.json["error"]

# 에이전트 실행 기록 저장 (가짜 에이전트)
app_mod.run_agent = lambda **kw: {"type": "post_check", "label": "글 점검", "result": {"summary": "s"},
                                  "tools_used": ["search_posts"], "stopped": "final", "log": [{"step": 0}]}
assert c.post("/api/agent/run", json={"title": "x", "editing_post_id": "3"}).status_code == 400
assert c.post("/api/agent/run", json={"title": "x", "editing_post_id": True}).status_code == 400
r = c.post("/api/agent/run", json={"title": "제목", "body": "본문", "editing_post_id": 3})
assert r.status_code == 200 and r.json["run_id"]
with db.get_conn() as conn:
    run = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (r.json["run_id"],)).fetchone()
assert run["type"] == "post_check" and json.loads(run["input"])["title"] == "제목"
assert json.loads(run["input"])["editing_post_id"] == 3
assert json.loads(run["tools_used"]) == ["search_posts"] and json.loads(run["result"]) == {"summary": "s"}

# 페이지
for path in ["/", f"/posts/{pid}", "/write", f"/posts/{pid}/edit", "/assistant"]:
    assert c.get(path).status_code == 200, path
assert "글 수정" in c.get(f"/posts/{pid}/edit").get_data(as_text=True)
print("ok")

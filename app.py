# Flask 앱, 라우트와 API
from flask import Flask, jsonify, render_template, request

from agent.agent import run_agent
from db import get_conn, init_db
from rag.answer import ask
from rag.documents import index_post
from rag.llm import LLMNotConfigured, embed

app = Flask(__name__)
app.json.ensure_ascii = False
init_db()

MAX_LEN = {"author": 30, "title": 100, "body": 5000, "tags": 200}


def error(message, status):
    return jsonify({"error": message}), status


def read_fields(data, required):
    """JSON 본문에서 필드를 꺼내 검증한다. 실패하면 (None, 오류 메시지)."""
    if not isinstance(data, dict):
        return None, "JSON 본문이 필요합니다."
    out = {}
    for name in required + ["tags"]:
        value = data.get(name, "")
        if not isinstance(value, str):
            return None, f"{name}은(는) 문자열이어야 합니다."
        value = value.strip()
        if name in required and not value:
            return None, f"{name}을(를) 입력하세요."
        if len(value) > MAX_LEN[name]:
            return None, f"{name}은(는) {MAX_LEN[name]}자 이하여야 합니다."
        out[name] = value
    return out, None


def normalize_tags(tags):
    return ",".join(dict.fromkeys(t.strip() for t in tags.split(",") if t.strip()))


def reindex(post_id):
    """글/댓글이 바뀌면 RAG chunk를 다시 만든다. 실패해도 글 저장은 유지한다."""
    try:
        with get_conn() as conn:
            index_post(conn, post_id, embed)
    except LLMNotConfigured:
        pass  # 키를 넣은 뒤 python -m rag.build_index로 한꺼번에 만들면 됨
    except Exception:
        app.logger.exception("게시글 %s 임베딩 실패", post_id)


def post_dict(row):
    post = dict(row)
    post["tags"] = [t for t in post["tags"].split(",") if t]
    return post


# ---------- 페이지 ----------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/posts/<int:post_id>")
def detail(post_id):
    return render_template("detail.html", post_id=post_id)


@app.route("/write")
def write():
    return render_template("write.html")


@app.route("/assistant")
def assistant():
    return render_template("assistant.html")


# ---------- API ----------

@app.get("/api/posts")
def list_posts():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT p.id, p.title, p.author, p.tags, p.created_at, COUNT(c.id) AS comment_count "
            "FROM posts p LEFT JOIN comments c ON c.post_id = p.id "
            "GROUP BY p.id ORDER BY p.id DESC"
        ).fetchall()
    return jsonify([post_dict(r) for r in rows])


@app.post("/api/posts")
def create_post():
    fields, err = read_fields(request.get_json(silent=True), ["author", "title", "body"])
    if err:
        return error(err, 400)
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO posts (title, author, body, tags) VALUES (?, ?, ?, ?)",
            (fields["title"], fields["author"], fields["body"], normalize_tags(fields["tags"])),
        )
    reindex(cur.lastrowid)
    return jsonify({"id": cur.lastrowid}), 201


@app.get("/api/posts/<int:post_id>")
def get_post(post_id):
    with get_conn() as conn:
        post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        if post is None:
            return error("게시글을 찾을 수 없습니다.", 404)
        comments = conn.execute(
            "SELECT id, author, body, created_at FROM comments WHERE post_id = ? ORDER BY id", (post_id,)
        ).fetchall()
    result = post_dict(post)
    result["comments"] = [dict(c) for c in comments]
    return jsonify(result)


@app.post("/api/posts/<int:post_id>/comments")
def create_comment(post_id):
    fields, err = read_fields(request.get_json(silent=True), ["author", "body"])
    if err:
        return error(err, 400)
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM posts WHERE id = ?", (post_id,)).fetchone() is None:
            return error("게시글을 찾을 수 없습니다.", 404)
        cur = conn.execute(
            "INSERT INTO comments (post_id, author, body) VALUES (?, ?, ?)",
            (post_id, fields["author"], fields["body"]),
        )
    reindex(post_id)
    return jsonify({"id": cur.lastrowid}), 201


@app.post("/api/rag/ask")
def rag_ask():
    data = request.get_json(silent=True)
    question = data.get("question") if isinstance(data, dict) else None
    if not isinstance(question, str) or not question.strip():
        return error("question을 입력하세요.", 400)
    if len(question) > 500:
        return error("question은 500자 이하여야 합니다.", 400)
    try:
        with get_conn() as conn:
            return jsonify(ask(conn, question.strip()))
    except LLMNotConfigured as e:
        return error(str(e), 503)
    except Exception:
        app.logger.exception("RAG 질의 실패")
        return error("AI 응답을 만들지 못했습니다. 잠시 후 다시 시도해 주세요.", 502)


@app.post("/api/agent/run")
def agent_run():
    """요청 문장(request) 또는 작성 중인 글(title, body, tags)을 받아 에이전트를 돌린다."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("JSON 본문이 필요합니다.", 400)
    fields = {}
    for name, limit in {"request": 500, "title": 100, "body": 5000, "tags": 200}.items():
        value = data.get(name, "")
        if not isinstance(value, str):
            return error(f"{name}은(는) 문자열이어야 합니다.", 400)
        if len(value) > limit:
            return error(f"{name}은(는) {limit}자 이하여야 합니다.", 400)
        fields[name] = value.strip()
    if not (fields["request"] or fields["title"] or fields["body"]):
        return error("request 또는 title/body를 입력하세요.", 400)
    try:
        result = run_agent(**fields)
    except LLMNotConfigured as e:
        return error(str(e), 503)
    except Exception:
        app.logger.exception("에이전트 실행 실패")
        return error("에이전트 실행에 실패했습니다. 잠시 후 다시 시도해 주세요.", 502)
    app.logger.info("agent %s stopped=%s tools=%s", result["type"], result["stopped"], result["tools_used"])
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True, port=5001)

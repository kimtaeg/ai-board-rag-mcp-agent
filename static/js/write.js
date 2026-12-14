// 글 작성 / 수정 (form에 data-post-id가 있으면 수정)
const editId = document.getElementById("post-form").dataset.postId;

if (editId) {
  fetch(`/api/posts/${editId}`)
    .then((res) => res.json())
    .then((post) => {
      if (post.error) return alert(post.error);
      const f = document.getElementById("post-form");
      f.author.value = post.author;
      f.title.value = post.title;
      f.body.value = post.body;
      f.tags.value = post.tags.join(", ");
    });
  document.querySelector('#post-form button[type="submit"]').textContent = "수정 저장";
}

document.getElementById("post-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch(editId ? `/api/posts/${editId}` : "/api/posts", {
    method: editId ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(Object.fromEntries(new FormData(e.target))),
  });
  const data = await res.json();
  if (!res.ok) return alert(data.error);
  location.href = `/posts/${data.id}`;
});

// ---------- AI로 점검: 에이전트가 tool을 써서 만든 최종 제안 ----------
const form = document.getElementById("post-form");
const checkBtn = document.getElementById("check-btn");
const resultEl = document.getElementById("check-result");

const TOOL_LABELS = { search_posts: "게시글 검색", get_post: "상세 조회", recommend_tags: "태그 추천" };
const EVENT_LABELS = { classify: "분류", tool_call: "tool 실행", tool_error: "tool 오류", blocked: "차단", final: "최종 답" };

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  node.append(...children.filter((c) => c != null));
  return node;
}

function section(title, ...children) {
  return el("section", { className: "check-section" }, el("h3", {}, title), ...children);
}

function currentTags() {
  return form.tags.value.split(",").map((t) => t.trim()).filter(Boolean);
}

function addTags(tags) {
  form.tags.value = [...new Set([...currentTags(), ...tags])].join(", ");
}

function logLine(e) {
  const parts = [`#${e.step}`, EVENT_LABELS[e.event] || e.event];
  if (e.label) parts.push(e.label);
  if (e.tool) parts.push(`${e.tool}(${typeof e.args === "string" ? e.args : JSON.stringify(e.args)})`);
  if (e.ok === false || e.error) parts.push(`실패: ${e.error}`);
  if (e.reason) parts.push(e.reason);
  if (e.forced) parts.push("(반복 한도 도달, 강제 종료)");
  parts.push(`${e.ms}ms`);
  return el("li", { className: e.event }, parts.join(" · "));
}

function render(data) {
  const r = data.result || {};
  const dup = r.duplicate || {};
  const nodes = [];

  const verdict = el("div", { className: `verdict ${dup.is_duplicate ? "warn" : "ok"}` },
    el("strong", {}, dup.is_duplicate ? "중복 의심" : "중복 아님"),
    dup.reason ? ` — ${dup.reason}` : "");
  if (dup.is_duplicate && dup.post_id) {
    verdict.append(" ", el("a", { href: `/posts/${dup.post_id}`, target: "_blank" }, `${dup.post_id}번 글 보기`));
  }
  nodes.push(verdict);
  if (r.summary) nodes.push(el("p", { className: "check-summary" }, r.summary));

  if (r.related_posts?.length) {
    nodes.push(section("관련 글", el("ul", { className: "related" }, ...r.related_posts.map((p) =>
      el("li", {}, el("a", { href: `/posts/${p.id}`, target: "_blank" }, p.title), p.reason ? ` — ${p.reason}` : "")))));
  }

  if (r.improved_title) {
    const apply = el("button", { type: "button", className: "small" }, "제목에 적용");
    apply.onclick = () => { form.title.value = r.improved_title; apply.textContent = "적용됨"; };
    nodes.push(section("개선 제목", el("div", { className: "row" }, el("span", {}, r.improved_title), apply)));
  }

  if (r.recommended_tags?.length) {
    const chips = r.recommended_tags.map((t) => {
      const chip = el("button", { type: "button", className: "tag", title: "태그에 추가" }, `+ ${t}`);
      chip.onclick = () => addTags([t]);
      return chip;
    });
    const all = el("button", { type: "button", className: "small" }, "모두 적용");
    all.onclick = () => addTags(r.recommended_tags);
    nodes.push(section("추천 태그", el("div", { className: "row" }, el("div", { className: "tags" }, ...chips), all)));
  }

  // 글 점검 형식이 아닌 답이 오면 그대로 보여 준다
  if (r.answer && !r.duplicate) nodes.push(el("p", {}, r.answer));

  nodes.push(section("사용한 tool", el("div", { className: "tags" },
    ...(data.tools_used.length ? data.tools_used.map((t) => el("span", { className: "tag" }, TOOL_LABELS[t] || t))
      : [el("span", { className: "muted" }, "없음")]))));

  nodes.push(el("details", { className: "agent-log" },
    el("summary", {}, `실행 로그 (${data.label} · ${data.log.length}단계 · ${data.stopped === "final" ? "정상 종료" : "반복 한도 도달"})`),
    el("ol", {}, ...data.log.map(logLine))));

  resultEl.replaceChildren(...nodes);
}

checkBtn.addEventListener("click", async () => {
  const fields = Object.fromEntries(new FormData(form));
  if (!fields.title.trim() && !fields.body.trim()) return alert("제목이나 본문을 먼저 입력하세요.");
  checkBtn.disabled = true;
  checkBtn.textContent = "점검 중...";
  resultEl.replaceChildren(el("p", { className: "muted" }, "에이전트가 비슷한 글을 찾고 태그를 고르는 중입니다..."));
  try {
    const res = await fetch("/api/agent/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        request: "작성 중인 글을 점검해줘", title: fields.title, body: fields.body, tags: fields.tags,
        editing_post_id: editId ? Number(editId) : null,
      }),
    });
    const data = await res.json();
    if (!res.ok) return resultEl.replaceChildren(el("p", { className: "error" }, data.error));
    render(data);
  } catch {
    resultEl.replaceChildren(el("p", { className: "error" }, "서버에 연결하지 못했습니다."));
  } finally {
    checkBtn.disabled = false;
    checkBtn.textContent = "AI로 점검";
  }
});

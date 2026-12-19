// AI 도우미: 요청 -> 에이전트(유형 분류 -> tool 호출) -> 답변 + 참고 게시글 + 사용한 tool + 실행 로그
const askForm = document.getElementById("ask-form");
const answerEl = document.getElementById("answer");

// 예시 버튼: 누르면 입력칸에 채움
for (const ex of askForm.querySelectorAll(".examples .tag")) {
  ex.addEventListener("click", () => {
    askForm.request.value = ex.textContent;
    askForm.request.focus();
  });
}

// 결과에 나온 글 번호들 (형식이 유형마다 달라서 한곳에 모음)
function postIdsOf(r) {
  const ids = [...(r.post_ids || []), ...(r.related_posts || []).map((p) => p.id)];
  if (r.duplicate?.is_duplicate && r.duplicate.post_id) ids.unshift(r.duplicate.post_id);
  return [...new Set(ids.filter(Number.isInteger))];
}

async function sourcesSection(ids) {
  if (!ids.length) return null;
  const titles = Object.fromEntries((await (await fetch("/api/posts")).json()).map((p) => [p.id, p.title]));
  const items = ids.filter((id) => titles[id]).map((id) =>
    el("li", {}, el("a", { href: `/posts/${id}` }, `${id}번 · ${titles[id]}`)));
  return items.length ? section("참고 게시글", el("ul", { className: "sources" }, ...items)) : null;
}

async function render(data) {
  const r = data.result || {};
  const nodes = [el("span", { className: "type-badge" }, `요청 유형: ${data.label}`)];
  const text = r.answer || r.summary || r.duplicate?.reason;
  if (text) nodes.push(el("p", { className: "answer-text" }, text));
  if (r.improved_title) nodes.push(section("개선 제목", el("p", {}, r.improved_title)));
  if (r.recommended_tags?.length) {
    nodes.push(section("추천 태그", el("div", { className: "tags" },
      ...r.recommended_tags.map((t) => el("span", { className: "tag" }, t)))));
  }
  nodes.push(await sourcesSection(postIdsOf(r)), toolsSection(data), logDetails(data));
  answerEl.replaceChildren(...nodes.filter(Boolean));
}

askForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const button = askForm.querySelector('button[type="submit"]');
  button.disabled = true;
  answerEl.replaceChildren(el("p", { className: "muted" }, "에이전트가 요청을 분류하고 게시글을 찾는 중입니다..."));
  try {
    const res = await fetch("/api/agent/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request: askForm.request.value }),
    });
    const data = await res.json();
    if (!res.ok) return answerEl.replaceChildren(el("p", { className: "error" }, data.error));
    await render(data);
  } catch {
    answerEl.replaceChildren(el("p", { className: "error" }, "서버에 연결하지 못했습니다."));
  } finally {
    button.disabled = false;
  }
});

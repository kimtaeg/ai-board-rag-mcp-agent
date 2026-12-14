// 에이전트 결과를 그리는 공용 함수 (글쓰기 "AI로 점검", AI 도우미에서 같이 씀)
const TOOL_LABELS = {
  search_posts: "게시글 검색", find_similar_posts: "유사 글 찾기", get_post: "상세 조회", recommend_tags: "태그 추천",
};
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

function toolsSection(data) {
  return section("사용한 tool", el("div", { className: "tags" },
    ...(data.tools_used.length ? data.tools_used.map((t) => el("span", { className: "tag" }, TOOL_LABELS[t] || t))
      : [el("span", { className: "muted" }, "없음")])));
}

function logDetails(data) {
  const how = data.stopped === "final" ? "정상 종료" : "반복 한도 도달";
  return el("details", { className: "agent-log" },
    el("summary", {}, `실행 로그 (${data.label} · ${data.log.length}단계 · ${how}${data.run_id ? ` · 기록 #${data.run_id}` : ""})`),
    el("ol", {}, ...data.log.map(logLine)));
}

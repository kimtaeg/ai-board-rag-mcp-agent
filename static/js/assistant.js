// AI 도우미: 질문 -> 답변 + 출처 게시글
const answerEl = document.getElementById("answer");
const sourcesEl = document.getElementById("sources");

document.getElementById("ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const button = e.target.querySelector("button");
  button.disabled = true;
  answerEl.textContent = "답변을 만드는 중...";
  sourcesEl.replaceChildren();
  try {
    const res = await fetch("/api/rag/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(e.target))),
    });
    const data = await res.json();
    if (!res.ok) {
      answerEl.textContent = data.error;
      return;
    }
    answerEl.textContent = data.answer;
    for (const s of data.sources) {
      const li = document.createElement("li");
      const link = document.createElement("a");
      link.href = `/posts/${s.post_id}`;
      link.textContent = `[${s.ref}] ${s.title}`;
      li.append(link, ` (유사도 ${s.score}) — ${s.snippet}`);
      sourcesEl.append(li);
    }
  } catch {
    answerEl.textContent = "서버에 연결하지 못했습니다.";
  } finally {
    button.disabled = false;
  }
});

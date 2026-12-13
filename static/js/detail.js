// 게시글 상세 + 댓글
const postId = document.getElementById("post").dataset.postId;

async function load() {
  const res = await fetch(`/api/posts/${postId}`);
  const post = await res.json();
  if (!res.ok) {
    document.getElementById("title").textContent = post.error;
    return;
  }
  document.getElementById("title").textContent = post.title;
  const meta = document.getElementById("meta");
  meta.replaceChildren(`${post.author} · ${post.created_at.slice(0, 16)}`);
  for (const t of post.tags) {
    const chip = document.createElement("span");
    chip.className = "tag";
    chip.textContent = t;
    meta.append(chip);
  }
  document.getElementById("body").textContent = post.body;
  const list = document.getElementById("comment-list");
  list.replaceChildren(
    ...post.comments.map((c) => {
      const li = document.createElement("li");
      const who = document.createElement("strong");
      who.textContent = c.author;
      li.append(who, ` ${c.body}`);
      return li;
    })
  );
}

document.getElementById("comment-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const res = await fetch(`/api/posts/${postId}/comments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(Object.fromEntries(new FormData(form))),
  });
  if (!res.ok) return alert((await res.json()).error);
  form.reset();
  load();
});

load();

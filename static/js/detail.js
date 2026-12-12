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
  document.getElementById("meta").textContent =
    `${post.author} · ${post.created_at} · ${post.tags.join(", ")}`;
  document.getElementById("body").textContent = post.body;
  const list = document.getElementById("comment-list");
  list.replaceChildren(
    ...post.comments.map((c) => {
      const li = document.createElement("li");
      li.textContent = `${c.author}: ${c.body}`;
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

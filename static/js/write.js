// 글 작성
document.getElementById("post-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/posts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(Object.fromEntries(new FormData(e.target))),
  });
  const data = await res.json();
  if (!res.ok) return alert(data.error);
  location.href = `/posts/${data.id}`;
});

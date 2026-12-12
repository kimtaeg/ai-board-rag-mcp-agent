// 게시글 목록 불러오기
fetch("/api/posts")
  .then((res) => res.json())
  .then((posts) => {
    const tbody = document.getElementById("post-list");
    for (const p of posts) {
      const tr = document.createElement("tr");
      const link = document.createElement("a");
      link.href = `/posts/${p.id}`;
      link.textContent = p.comment_count ? `${p.title} [${p.comment_count}]` : p.title;
      const cells = [link, p.author, p.tags.join(", "), p.created_at];
      for (const c of cells) {
        const td = document.createElement("td");
        td.append(c);
        tr.append(td);
      }
      tbody.append(tr);
    }
  });

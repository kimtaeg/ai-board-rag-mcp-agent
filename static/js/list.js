// 게시글 목록 불러오기
function tagChips(tags) {
  const box = document.createElement("div");
  box.className = "tags";
  for (const t of tags) {
    const chip = document.createElement("span");
    chip.className = "tag";
    chip.textContent = t;
    box.append(chip);
  }
  return box;
}

fetch("/api/posts")
  .then((res) => res.json())
  .then((posts) => {
    const tbody = document.getElementById("post-list");
    for (const p of posts) {
      const tr = document.createElement("tr");
      const link = document.createElement("a");
      link.href = `/posts/${p.id}`;
      link.textContent = p.title;
      const titleCell = [link];
      if (p.comment_count) {
        const count = document.createElement("span");
        count.className = "comment-count";
        count.textContent = `[${p.comment_count}]`;
        titleCell.push(count);
      }
      const cells = [titleCell, p.author, tagChips(p.tags), p.created_at.slice(0, 16)];
      for (const c of cells) {
        const td = document.createElement("td");
        td.append(...[].concat(c));
        tr.append(td);
      }
      tbody.append(tr);
    }
  });

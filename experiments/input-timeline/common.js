const $ = id => document.getElementById(id);
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const viewer = name => "/?video=" + encodeURIComponent(name);

async function get(path, options) {
  const answer = await fetch(path, options).catch(() => { throw new Error("서버와 연결이 끊겼습니다. 서버를 켜고 새로고침해 주세요."); });
  if (!answer.ok) throw new Error(await answer.text());
  return answer.json();
}

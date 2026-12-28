/* Tiny UI helpers: safe rendering, API calls, login and tabs. No build step needed. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => Number(v ?? 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = v => v == null ? "–" : (v * 100).toFixed(1) + "%";
const when = t => t ? new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
const tag = (text, kind = "") => `<span class="tag ${kind}">${esc(text)}</span>`;

const session = { token: null, user: null };

function toast(message, bad = false) {
  const t = document.createElement("div");
  t.className = "toast" + (bad ? " bad" : "");
  t.setAttribute("role", "status");
  t.textContent = message;
  document.body.append(t);
  setTimeout(() => t.remove(), 4500);
}

async function api(path, body, method) {
  const opts = { method: method || (body === undefined ? "GET" : "POST"), headers: {} };
  if (session.token) opts.headers.Authorization = "Bearer " + session.token;
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const msg = typeof data.detail === "string" ? data.detail : "Request failed (" + r.status + ")";
    toast(msg, true);
    throw new Error(msg);
  }
  return data;
}

function table(rows, cols, opts = {}) {
  if (!rows.length) return `<p class="empty">${esc(opts.empty || "Nothing here yet.")}</p>`;
  const head = cols.map(c => `<th class="${c.num ? "num" : ""}">${esc(c.label)}</th>`).join("");
  const body = rows.map((r, i) => {
    const cells = cols.map(c => `<td class="${c.num ? "num" : ""}">${c.html ? c.html(r) : esc(r[c.key])}</td>`).join("");
    return `<tr ${opts.click ? `tabindex="0" data-row="${i}"` : ""}>${cells}</tr>`;
  }).join("");
  return `<div class="scroll"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function onRows(root, rows, fn) {
  $$("tr[data-row]", root).forEach(tr => {
    const go = () => { $$("tr.on", root).forEach(x => x.classList.remove("on")); tr.classList.add("on"); fn(rows[+tr.dataset.row]); };
    tr.onclick = go;
    tr.onkeydown = e => { if (e.key === "Enter") go(); };
  });
}

const stats = items => `<div class="stats">${items.map(([label, value, hint]) =>
  `<div class="stat"><span>${esc(label)}</span><b>${esc(value)}</b>${hint ? `<small>${esc(hint)}</small>` : ""}</div>`).join("")}</div>`;

function bars(rows, label, value, fmt = num) {
  const max = Math.max(...rows.map(r => Math.abs(r[value])), 1e-9);
  return `<div class="bars">${rows.map(r => `<div><span title="${esc(r[label])}">${esc(r[label])}</span><i style="width:${Math.max(1, Math.abs(r[value]) / max * 100)}%"></i><b>${esc(fmt(r[value]))}</b></div>`).join("")}</div>`;
}

/* App({ tabs: [{ id, label, roles?, render(root) }], login: true }) */
async function App(cfg) {
  const nav = $("nav"), main = $("main");
  let active = null;
  async function show(id) {
    const tabs = cfg.tabs.filter(t => !t.roles || (session.user && t.roles.includes(session.user.role)));
    const t = tabs.find(x => x.id === id) || tabs[0];
    active = t.id;
    nav.innerHTML = tabs.map(x => `<button data-t="${x.id}" ${x.id === active ? 'aria-current="page"' : ""}>${esc(x.label)}</button>`).join("");
    $$("button", nav).forEach(b => b.onclick = () => show(b.dataset.t));
    // Each visit draws into its own box. If the person has already moved on, a late answer lands in a detached box.
    const box = document.createElement("div");
    box.innerHTML = `<p class="empty">Loading…</p>`;
    main.replaceChildren(box);
    try { await t.render(box); } catch (e) { if (box.isConnected) box.innerHTML = `<p class="empty">${esc(e.message)}</p>`; }
  }
  App.show = show;
  App.refresh = () => show(active);
  if (cfg.login !== false) {
    const users = await (await fetch("/api/demo-users")).json();
    const box = $("#who");
    box.innerHTML = `<label>Signed in as <select>${users.map(u => `<option value="${esc(u.id)}">${esc(u.name)} · ${esc(u.role)}</option>`).join("")}</select></label>`;
    const sel = $("select", box);
    const login = async () => {
      const r = await api("/api/login", { user: sel.value, password: "demo" });
      session.token = r.token; session.user = r.user;
      await show(active);
    };
    sel.onchange = login;
    try { await login(); } catch { main.innerHTML = `<p class="empty">Sign-in failed. If you set DEMO_PASSWORD, use the API or connect SSO.</p>`; }
  } else await show();
}

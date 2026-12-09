/* المحادثات بنمط Odoo (مطابق للمرجع): فقاعة ثابتة → لوحة محادثات → نافذة محادثة (تصغير = شريط 52px). */
(() => {
  "use strict";
  const nav = document.querySelector('[data-ox-chat="toggle"]');
  const legacy = document.getElementById("chat-api");
  if (!legacy) return;
  const U = { state: legacy.dataset.url, read: legacy.dataset.read, direct: legacy.dataset.direct, groups: legacy.dataset.groups, send: legacy.dataset.send };
  const csrf = () => { const m = document.querySelector('meta[name="csrf-token"]'); return (m && m.content) || ""; };
  const ss = { get: (k) => { try { return JSON.parse(sessionStorage.getItem(k)); } catch (e) { return null; } }, set: (k, v) => { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const h = (tag, attrs, ...kids) => {
    const el = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v === null || v === undefined || v === false) return;
      if (k === "class") el.className = v; else if (k === "text") el.textContent = v;
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    });
    kids.flat().forEach((c) => { if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : document.createTextNode(c)); });
    return el;
  };
  const api = async (url, opts = {}) => {
    const o = { credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" }, ...opts };
    if (o.method && o.method !== "GET") o.headers["X-CSRFToken"] = csrf();
    const r = await fetch(url, o);
    if (!r.ok) { let m = "تعذّر تنفيذ الطلب."; try { m = (await r.json()).error || m; } catch (e) {} throw new Error(m); }
    return r.json();
  };
  const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" }, body: JSON.stringify(body) });
  const ini = (t) => { const w = (t || "").trim().split(/\s+/).filter((x) => x && !x.endsWith(".")); return w.length > 1 ? w[0][0] + w[1][0] : (w[0] || t || "؟").slice(0, 2); };
  const EMOJI = ["😀", "😂", "😊", "😍", "👍", "🙏", "👏", "🎉", "❤️", "😢", "😮", "🤝", "✅", "❌", "⚠️", "⏰", "👌", "🔔"];
  const ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/></svg>';

  // view: bubble | list | win
  const S = { st: null, cur: ss.get("oxc.cur"), view: ss.get("oxc.cur") ? "win" : "bubble", min: !!ss.get("oxc.min"), mode: "list", filter: "all", q: "", timer: null, key: "", group: false, picked: new Set(), notifHidden: false };

  const sys = h("div", { class: "oxc-sys" });
  const panel = h("div", { class: "oxc-panel", hidden: true, role: "dialog", "aria-label": "المحادثات" });
  const win = h("div", { class: "oxc-win", hidden: true, role: "dialog" });
  const maxEl = h("div", { class: "oxc-max", hidden: true, role: "dialog", "aria-modal": "true", "aria-label": "المحادثات" });
  const bubble = h("button", { class: "oxc-bubble", type: "button", "aria-label": "المحادثات", onclick: () => go("list") });
  bubble.innerHTML = ICON;
  const bbadge = h("span", { class: "oxc-badge", hidden: true }); bubble.append(bbadge);
  sys.append(panel, win, maxEl, bubble); document.body.append(sys);

  const conv = (id) => S.st && S.st.conversations.find((c) => c.id === id);
  const setBadges = (n) => { bbadge.textContent = n; bbadge.hidden = !n; const b = document.getElementById("chat-badge"); if (b) { b.textContent = n; b.hidden = !n; } };

  function go(v) {
    S.view = v; if (v === "list") { S.mode = "list"; S.q = ""; S.group = false; }
    if (v === "bubble") { S.cur = null; S.min = false; }
    ss.set("oxc.cur", S.cur); ss.set("oxc.min", S.min); S.key = "";
    if (v !== "bubble") load(); else render();
  }
  function openConv(id) { S.cur = id; S.min = false; S.view = "win"; ss.set("oxc.cur", id); ss.set("oxc.min", false); S.key = ""; load(); }
  function goMax() { S.view = "max"; S.min = false; if (!S.cur && S.st && S.st.conversations.length) S.cur = S.st.conversations[0].id; ss.set("oxc.cur", S.cur); ss.set("oxc.min", false); S.key = ""; load(); }
  function toggleMin() { S.min = !S.min; ss.set("oxc.min", S.min); S.key = ""; render(); if (!S.min) load(); }

  async function load() {
    try {
      S.st = await api(U.state + (S.view === "win" && S.cur ? "?conversation_id=" + S.cur : ""));
      setBadges(S.st.total_unread);
      if (S.view === "win" && S.cur && !conv(S.cur)) { S.cur = null; S.view = "bubble"; ss.set("oxc.cur", null); }
      const c = S.view === "win" && !S.min && conv(S.cur);
      if (c && c.unread_count) post(U.read, { conversation_id: S.cur }).catch(() => {});
      S.err = false;
    } catch (e) { S.err = true; }
    render();
  }
  function tick() { const need = S.view !== "bubble"; if (need && !S.timer) S.timer = setInterval(load, 6000); if (!need && S.timer) { clearInterval(S.timer); S.timer = null; } }

  function render() { bubble.hidden = S.view !== "bubble"; panel.hidden = S.view !== "list"; win.hidden = S.view !== "win"; maxEl.hidden = S.view !== "max"; if (S.view === "list") renderPanel(); if (S.view === "win") renderWin(); if (S.view === "max") renderMax(); tick(); }

  function renderPanel() {
    const hadFocus = document.activeElement && document.activeElement.classList.contains("oxc-q");
    panel.textContent = "";
    const dir = S.mode === "dir";
    panel.append(h("div", { class: "oxc-ph" }, h("b", { text: dir ? "محادثة جديدة" : "💬 المحادثات" }),
      h("div", { class: "oxc-acts" }, h("button", { class: "oxc-new", type: "button", text: dir ? "رجوع" : "+ محادثة", onclick: () => { S.mode = dir ? "list" : "dir"; S.q = ""; S.group = false; S.picked.clear(); renderPanel(); } }), h("span", { class: "oxc-x", role: "button", "aria-label": "إغلاق", text: "✕", onclick: () => go("bubble") }))));
    const q = h("input", { class: "oxc-q", type: "text", placeholder: dir ? "ابحث عن زميل..." : "ابحث في المحادثات...", value: S.q, oninput: (e) => { S.q = e.target.value; renderPanel(); } });
    panel.append(h("div", { class: "oxc-sbox" }, q));
    if (!S.st) { panel.append(h("div", { class: "oxc-empty", text: S.err ? "تعذّر تحميل المحادثات." : "جارٍ التحميل…" })); return; }
    dir ? renderDir() : renderList();
    if (hadFocus) { q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
  }
  function renderList() {
    const tabs = [["all", "الكل"], ["unread", "غير مقروء"], ["group", "مجموعات"]];
    panel.append(h("div", { class: "oxc-tabs" }, tabs.map(([k, t]) => h("button", { class: "oxc-tab" + (S.filter === k ? " on" : ""), type: "button", text: t, onclick: () => { S.filter = k; renderPanel(); } }))));
    const box = h("div", { class: "oxc-list" });
    if ("Notification" in window && Notification.permission === "default" && !S.notifHidden) {
      box.append(h("div", { class: "oxc-notify" }, h("span", { text: "🔔" }), h("div", { class: "oxc-info" }, h("b", { text: "تفعيل الإشعارات" }), h("div", { text: "ابقَ على اطلاع: فعّل إشعارات المتصفح." })),
        h("button", { class: "oxc-enable", type: "button", text: "تفعيل", onclick: () => { try { Notification.requestPermission().finally(() => { S.notifHidden = true; renderPanel(); }); } catch (e) { S.notifHidden = true; renderPanel(); } } })));
    }
    const q = S.q.trim();
    const list = S.st.conversations.filter((c) => (S.filter === "all" || (S.filter === "unread" && c.unread_count) || (S.filter === "group" && c.type === "GROUP")) && (!q || (c.display_title || "").includes(q)));
    if (!list.length) box.append(h("div", { class: "oxc-empty", text: "لا توجد محادثات. اضغط «+ محادثة» لبدء واحدة." }));
    rowsFor(list).forEach((n) => box.append(n));
    panel.append(box);
  }
  const userInfo = (id) => ((S.st && S.st.chat_users) || []).find((u) => u.id === id) || {};
  const isOnline = (id) => !!(S.st && (S.st.online_user_ids || []).indexOf(id) >= 0);
  function rowsFor(list, opts) {
    const o = opts === true ? { keepView: true } : (opts || {});
    return list.map((c) => { const lm = c.last_message; const grp = c.type === "GROUP";
      const ui = grp ? {} : userInfo(c.peer_id);
      const snippet = lm ? (lm.text || (lm.attachment ? "📎 " + lm.attachment.name : "—")) : "—";
      return h("button", { class: "oxc-row" + (c.unread_count ? " unread" : ""), type: "button", onclick: () => {
        if (o.keepView) { S.cur = c.id; S.min = false; ss.set("oxc.cur", c.id); S.key = ""; load(); }
        else openConv(c.id);
      } },
        h("span", { class: "oxc-av" + (grp ? " alt" : "") }, ini(c.display_title)),
        !grp && isOnline(c.peer_id) ? h("span", { class: "oxc-dot", title: "متصل الآن" }) : null,
        h("span", { class: "oxc-info" }, h("div", { class: "oxc-name", text: c.display_title }),
          h("div", { class: "oxc-msg1", text: snippet }),
          o.rich && (grp || ui.unit) ? h("span", { class: "oxc-chip", text: grp ? "مجموعة" : ui.unit }) : null),
        o.rich && lm ? h("span", { class: "oxc-row-time", text: lm.time_short }) : null,
        c.unread_count ? h("span", { class: "oxc-badge", text: c.unread_count }) : null); });
  }
  function renderDir() {
    const picked = S.picked, q = S.q.trim();
    const gname = h("input", { placeholder: "اسم المجموعة", "aria-label": "اسم المجموعة" });
    panel.append(h("div", { class: "oxc-tabs" }, h("button", { class: "oxc-tab" + (S.group ? " on" : ""), type: "button", text: "مجموعة جديدة", onclick: () => { S.group = !S.group; picked.clear(); renderPanel(); } })));
    if (S.group) panel.append(h("div", { class: "oxc-grp" }, gname, h("button", { class: "oxc-new", type: "button", text: "إنشاء", onclick: async () => {
      if (!gname.value.trim() || !picked.size) return; try { const r = await post(U.groups, { name: gname.value.trim(), member_ids: Array.from(picked) }); picked.clear(); S.group = false; await load(); openConv(r.conversation.id); } catch (e) {} } })));
    const box = h("div", { class: "oxc-list" });
    S.st.chat_users.filter((u) => u.id !== S.st.current_user_id && (!q || (u.full_name || "").includes(q) || (u.job_title || "").includes(q))).forEach((u) => {
      const row = h("button", { class: "oxc-row" + (picked.has(u.id) ? " unread" : ""), type: "button", onclick: async () => {
        if (S.group) { picked.has(u.id) ? picked.delete(u.id) : picked.add(u.id); row.classList.toggle("unread", picked.has(u.id)); return; }
        try { const r = await post(U.direct, { target_user_id: u.id }); await load(); openConv(r.conversation.id); } catch (e) {} } },
        h("span", { class: "oxc-av" }, ini(u.full_name)),
        h("span", { class: "oxc-info" }, h("div", { class: "oxc-name", text: u.full_name }), h("div", { class: "oxc-msg1", text: (u.is_online ? "● متصل · " : "") + (u.job_title || u.unit) })));
      box.append(row);
    });
    panel.append(box);
  }

  // مرفقات المحادثة: صورة مصغّرة داخل الفقاعة أو بطاقة ملف، والنقر يفتح عارضاً بملء الشاشة (Esc للإغلاق).
  const FILE_ICON = { pdf: "📕", office: "📘", archive: "🗜️", audio: "🎵", video: "🎬", csv: "📊", json: "🧾", text: "📄", other: "📎" };
  const fmtSize = (n) => { n = Number(n) || 0; return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? Math.round(n / 1024) + " KB" : n + " B"; };
  let viewer = null;
  function closeViewer() { if (viewer) { viewer.remove(); viewer = null; } }
  function openViewer(a) {
    closeViewer();
    let body;
    if (a.preview_kind === "image") body = h("img", { class: "oxc-v-img", src: a.preview_url, alt: a.name });
    else if (a.preview_kind === "pdf") body = h("iframe", { class: "oxc-v-frame", src: a.preview_url, title: a.name });
    else if (a.preview_kind === "video") body = h("video", { class: "oxc-v-img", src: a.preview_url, controls: true });
    else if (a.preview_kind === "audio") body = h("audio", { src: a.preview_url, controls: true });
    else body = h("div", { class: "oxc-v-none" }, h("div", { class: "oxc-v-ic", text: FILE_ICON[a.preview_kind] || FILE_ICON.other }), h("p", { text: "لا تتوفر معاينة لهذا النوع من الملفات." }), h("a", { class: "oxc-v-dl", href: a.download_url, text: "تنزيل الملف" }));
    viewer = h("div", { class: "oxc-v", role: "dialog", "aria-modal": "true", "aria-label": a.name, onclick: (e) => { if (e.target === viewer || e.target.classList.contains("oxc-v-body")) closeViewer(); } },
      h("div", { class: "oxc-v-bar" },
        h("button", { class: "oxc-v-x", type: "button", "aria-label": "إغلاق", text: "×", onclick: closeViewer }),
        h("div", { class: "oxc-v-t" }, h("b", { text: a.name }), h("small", { text: fmtSize(a.size) })),
        h("a", { class: "oxc-v-dl", href: a.download_url, download: a.name, text: "تنزيل" })),
      h("div", { class: "oxc-v-body" }, body));
    document.body.append(viewer);
    viewer.querySelector(".oxc-v-x").focus();
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && viewer) { e.stopImmediatePropagation(); closeViewer(); } }, true);
  function attNode(a) {
    const open = () => openViewer(a);
    if (a.preview_kind === "image") return h("button", { class: "oxc-th", type: "button", "aria-label": "فتح الصورة " + a.name, onclick: open }, h("img", { src: a.preview_url, alt: a.name, loading: "lazy" }));
    return h("button", { class: "oxc-file", type: "button", onclick: open },
      h("span", { class: "oxc-file-ic", text: FILE_ICON[a.preview_kind] || FILE_ICON.other }),
      h("span", { class: "oxc-file-i" }, h("b", { text: a.name }), h("small", { text: fmtSize(a.size) + (a.preview_kind === "pdf" ? " · PDF" : "") })));
  }
  function dayLabel(d) {
    const pad = (n) => String(n).padStart(2, "0");
    const iso = (x) => x.getFullYear() + "-" + pad(x.getMonth() + 1) + "-" + pad(x.getDate());
    const now = new Date();
    if (d === iso(now)) return "اليوم";
    if (d === iso(new Date(now.getTime() - 86400000))) return "أمس";
    const p = d.split("-"); return p[2] + "/" + p[1] + "/" + p[0];
  }
  function paintThread(box, c) {
    if (!S.st) { box.textContent = ""; box.append(h("div", { class: "oxc-state", text: "جارٍ التحميل…" })); return; }
    if (!c) { box.textContent = ""; box.append(h("div", { class: "oxc-state" }, h("div", { text: "💬" }), h("p", { text: "اختر محادثة من القائمة." }))); return; }
    const msgs = (S.st.messages || []).filter((m) => m.conversation_id === S.cur);
    const key = S.cur + ":" + msgs.length + ":" + (msgs.length ? msgs[msgs.length - 1].id : 0);
    if (box.dataset.key === key) return; box.dataset.key = key;
    const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 60 || !box.children.length;
    box.textContent = "";
    if (!msgs.length) box.append(h("div", { class: "oxc-state" }, h("div", { text: "💬" }), h("p", { text: "ابدأ المحادثة بكتابة رسالة." })));
    let prevDay = "";
    msgs.forEach((m) => { const me = m.sender_id === S.st.current_user_id;
      const day = (m.created_at || "").slice(0, 10);
      if (day && day !== prevDay) { prevDay = day; box.append(h("div", { class: "oxc-day", text: dayLabel(day) })); }
      box.append(h("div", { class: "oxc-m" + (me ? " me" : "") }, me || c.type !== "GROUP" ? null : h("b", { text: m.sender_name }), m.text || null,
        m.attachment ? attNode(m.attachment) : null, h("small", {}, m.time_short,
          me ? h("span", { class: "oxc-tick" + ((m.read_by_ids || []).filter((id) => id !== S.st.current_user_id).length ? " read" : ""), text: (m.read_by_ids || []).filter((id) => id !== S.st.current_user_id).length ? " ✓✓" : " ✓" }) : null))); });
    if (atEnd) box.scrollTop = box.scrollHeight;
  }
  function renderWin() {
    win.classList.toggle("min", S.min);
    if (!win.firstChild) buildWin();
    const c = conv(S.cur);
    const title = c ? c.display_title : "…";
    win.querySelector(".oxc-wu span").textContent = title; win.querySelector(".oxc-wu .oxc-av").textContent = ini(title);
    if (!c) return;
    paintThread(win.querySelector(".oxc-msgs"), c);
  }
  // نافذة التكبير: قائمة المحادثات والمحادثة جنب بعض، بحجم كبير زي واتساب ويب
  function peerStatus(c) {
    if (!c) return "";
    if (c.type === "GROUP") return "مجموعة · " + ((c.member_ids || []).length) + " أعضاء";
    const online = S.st && (S.st.online_user_ids || []).indexOf(c.peer_id) >= 0;
    return online ? "متصل الآن" : "غير متصل";
  }
  function renderMax() {
    if (!maxEl.firstChild) buildMax();
    const c = conv(S.cur);
    const ttl = maxEl.querySelector(".oxc-max-th");
    if (ttl) {
      ttl.querySelector(".oxc-av").textContent = c ? ini(c.display_title) : "؟";
      ttl.querySelector("b").textContent = c ? c.display_title : "اختر محادثة";
      ttl.querySelector("small").textContent = peerStatus(c);
    }
    const listBox = maxEl.querySelector(".oxc-max-list .oxc-list");
    listBox.textContent = "";
    if (!S.st) { listBox.append(h("div", { class: "oxc-empty", text: S.err ? "تعذّر تحميل المحادثات." : "جارٍ التحميل…" })); }
    else {
      const q = (S.mq || "").trim();
      const list = S.st.conversations.filter((x) => !q || (x.display_title || "").includes(q));
      if (!list.length) listBox.append(h("div", { class: "oxc-empty", text: "لا توجد محادثات." }));
      rowsFor(list, { keepView: true, rich: true }).forEach((n) => listBox.append(n));
    }
    if (c) paintThread(maxEl.querySelector(".oxc-msgs"), c);
  }
  function buildMax() {
    const listBox = h("div", { class: "oxc-list" });
    const search = h("input", { class: "oxc-q", type: "text", placeholder: "ابحث في المحادثات…", "aria-label": "بحث",
      oninput: (e) => { S.mq = e.target.value; const b = maxEl.querySelector(".oxc-max-list .oxc-list"); b.textContent = ""; const q = S.mq.trim(); const list = (S.st ? S.st.conversations : []).filter((x) => !q || (x.display_title || "").includes(q)); if (!list.length) b.append(h("div", { class: "oxc-empty", text: "لا توجد محادثات." })); rowsFor(list, { keepView: true, rich: true }).forEach((n) => b.append(n)); } });
    const ttl = h("div", { class: "oxc-max-th" }, h("div", { class: "oxc-av", text: "؟" }), h("div", { class: "oxc-max-ti" }, h("b", { text: "اختر محادثة" }), h("small", { text: "" })));
    maxEl.append(h("div", { class: "oxc-max-win" },
      h("div", { class: "oxc-max-h" }, h("b", { text: "المحادثات" }),
        h("div", { class: "oxc-acts" },
          h("span", { role: "button", "aria-label": "تصغير", title: "تصغير", text: "—", onclick: () => { S.view = "win"; S.min = false; toggleMin(); } }),
          h("span", { role: "button", "aria-label": "استعادة الحجم", title: "استعادة الحجم", text: "▢", onclick: () => { S.view = "win"; S.key = ""; render(); } }),
          h("span", { role: "button", "aria-label": "إغلاق", title: "إغلاق", text: "✕", onclick: () => go("bubble") }))),
      h("div", { class: "oxc-max-body" },
        h("div", { class: "oxc-max-list" }, h("div", { class: "oxc-sbox" }, search), listBox),
        h("div", { class: "oxc-max-thread" }, ttl, h("div", { class: "oxc-msgs" }), composerNode()))));
    maxEl.addEventListener("click", (e) => { if (e.target === maxEl) { S.view = "win"; S.key = ""; render(); } });
  }
  function composerNode() {
    const inp = h("input", { type: "text", placeholder: "اكتب رسالة…", "aria-label": "رسالة" });
    const file = h("input", { type: "file", hidden: true }); const fn = h("div", { class: "oxc-fn", hidden: true });
    const emo = h("div", { class: "oxc-emo", hidden: true }, EMOJI.map((e) => h("button", { type: "button", text: e, onclick: () => { inp.value += e; emo.hidden = true; inp.focus(); } })));
    const send = async () => {
      if (!S.cur) return;
      if (!inp.value.trim() && !file.files.length) return;
      const fd = new FormData(); fd.append("conversation_id", S.cur); fd.append("text", inp.value); if (file.files[0]) fd.append("attachment", file.files[0]);
      try { await api(U.send, { method: "POST", body: fd }); inp.value = ""; file.value = ""; fn.hidden = true; S.key = ""; load(); } catch (e) { fn.textContent = e.message; fn.hidden = false; }
    };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); send(); } });
    file.addEventListener("change", () => { fn.textContent = file.files[0] ? "📎 " + file.files[0].name : ""; fn.hidden = !file.files[0]; });
    return h("div", { class: "oxc-foot" }, emo, h("div", { class: "oxc-ig" }, inp,
      h("button", { class: "oxc-ib", type: "button", "aria-label": "إرفاق", text: "📎", onclick: () => file.click() }), file,
      h("button", { class: "oxc-ib", type: "button", "aria-label": "إيموجي", text: "😊", onclick: () => { emo.hidden = !emo.hidden; } }),
      h("button", { class: "oxc-ib", type: "button", "aria-label": "إرسال", text: "➤", onclick: send })), fn);
  }
  function buildWin() {
    win.append(
      h("div", { class: "oxc-wh", onclick: toggleMin }, h("div", { class: "oxc-wu" }, h("div", { class: "oxc-av" }), h("span")),
        h("div", { class: "oxc-acts" },
          h("span", { role: "button", "aria-label": "تكبير", title: "تكبير", text: "⤢", onclick: (e) => { e.stopPropagation(); goMax(); } }),
          h("span", { role: "button", "aria-label": "تصغير", title: "تصغير", text: "—", onclick: (e) => { e.stopPropagation(); toggleMin(); } }),
          h("span", { role: "button", "aria-label": "إغلاق", title: "إغلاق", text: "✕", onclick: (e) => { e.stopPropagation(); go("bubble"); } }))),
      h("div", { class: "oxc-msgs" }),
      composerNode());
  }

  if (nav) nav.addEventListener("click", (e) => { e.preventDefault(); if (S.view === "list") go("bubble"); else go("list"); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.view === "list") go("bubble"); if (e.key === "Escape" && S.view === "max") { S.view = "win"; S.key = ""; render(); } });
  render(); load();
})();

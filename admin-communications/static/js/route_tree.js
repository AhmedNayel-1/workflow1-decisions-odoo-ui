/* شجرة التوجيه/الإحالة: زر (+/-) على كل عقدة لها فروع.
   - المستوى الأول مفتوح، وما تحته مطوي.
   - الحالة تُحفظ في الجلسة فتبقى عند الرجوع خطوة أو إعادة تحميل.
   - البحث يفتح الفروع المطابقة، ومسحه يعيد الحالة السابقة.
   - الزر عنصر <button> حقيقي: يصل إليه Tab ويُفعَّل بـ Enter أو المسافة. */
(function () {
  "use strict";
  var STORE = "rt-tree-state";
  var state = {};
  try { state = JSON.parse(sessionStorage.getItem(STORE) || "{}") || {}; } catch (e) { state = {}; }
  function save() { try { sessionStorage.setItem(STORE, JSON.stringify(state)); } catch (e) {} }

  function roots() { return Array.prototype.slice.call(document.querySelectorAll("ul.rt-root")); }
  function rootKey(root) { return location.pathname + "|" + roots().indexOf(root); }
  function kidsUl(li) { return li.querySelector(":scope > ul.rt-list"); }

  function pathOf(li) {
    var parts = [], node = li;
    while (node && node.tagName === "LI") {
      parts.unshift(Array.prototype.indexOf.call(node.parentElement.children, node));
      node = node.parentElement.closest("li");
    }
    return parts.join(".");
  }
  function depthOf(li) {
    var d = 0, p = li.parentElement.closest("li");
    while (p) { d++; p = p.parentElement.closest("li"); }
    return d;
  }
  function countInside(li) {
    var ul = kidsUl(li);
    if (!ul) return 0;
    return ul.querySelectorAll("li.rt-user").length + ul.querySelectorAll("input[data-route]").length;
  }
  function setOpen(li, open, persist, rk) {
    li.classList.toggle("rt-closed", !open);
    var btn = li.querySelector(":scope > .rt-tg");
    if (btn) {
      btn.textContent = open ? "\u2212" : "+";
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.setAttribute("aria-label", open ? "طيّ الفروع" : "فتح الفروع");
      btn.title = open ? "طيّ الفروع" : "فتح الفروع";
    }
    if (persist && rk) { state[rk + "#" + pathOf(li)] = open ? 1 : 0; save(); }
  }
  function savedFor(li, rk) {
    var v = state[rk + "#" + pathOf(li)];
    return v === undefined ? depthOf(li) === 0 : !!v;
  }

  function init(root) {
    if (root.dataset.rtReady === "1") return;
    root.dataset.rtReady = "1";
    var rk = rootKey(root);
    Array.prototype.forEach.call(root.querySelectorAll("li.rt-node"), function (li) {
      var ul = kidsUl(li);
      if (!ul) return;
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rt-tg";
      li.insertBefore(btn, li.firstChild);
      var n = countInside(li);
      if (n) {
        var pill = document.createElement("span");
        pill.className = "rt-cnt";
        pill.textContent = String(n);
        pill.title = n + " عنصر داخل هذا الفرع";
        var unit = li.querySelector(":scope > .rt-unit");
        if (unit) unit.appendChild(pill); else li.insertBefore(pill, ul);
      }
      setOpen(li, savedFor(li, rk), false, rk);
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(li, li.classList.contains("rt-closed"), true, rk);
      });
    });

    var q = root.previousElementSibling;
    if (q && q.tagName === "INPUT") {
      q.addEventListener("input", function () {
        var t = q.value.trim().toLowerCase();
        Array.prototype.forEach.call(root.querySelectorAll("li.rt-node"), function (li) {
          if (!kidsUl(li)) return;
          if (!t) { setOpen(li, savedFor(li, rk), false, rk); return; }
          if (li.textContent.toLowerCase().indexOf(t) > -1) setOpen(li, true, false, rk);
        });
      });
    }
  }

  function boot() { roots().forEach(init); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();

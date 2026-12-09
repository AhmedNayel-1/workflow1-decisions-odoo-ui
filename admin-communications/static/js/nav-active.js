/* تمييز بند الترويسة الحالي حسب المسار (بادئة الرابط) في كل التطبيقات */
(function () {
  "use strict";

  var navs = document.querySelectorAll("nav.ox-menus");
  if (!navs.length) return;

  var raw = location.pathname.replace(/\/+$/, "");
  var path = raw || "/";

  /* شاشة اختيار التطبيقات: لا يوجد بند حالي */
  if (path === "/apps" || path.indexOf("/apps/") === 0) return;

  var params = new URLSearchParams(location.search);

  function normPath(p) {
    var out = String(p || "").replace(/\/+$/, "");
    return out || "/";
  }

  function scoreLink(href) {
    if (!href) return -1;
    var url;
    try {
      url = new URL(href, location.origin);
    } catch (e) {
      return -1;
    }
    if (url.origin !== location.origin) return -1;
    var lp = normPath(url.pathname);
    var hit = path === lp || (lp !== "/" && path.indexOf(lp + "/") === 0);
    if (!hit) return -1;
    var ok = true;
    url.searchParams.forEach(function (v, k) {
      if (params.get(k) !== v) ok = false;
    });
    return (lp === "/" ? 1 : lp.length) + (ok ? 0.5 : 0);
  }

  function isPrefix(prefix) {
    var p = normPath(prefix);
    if (p === "/") return path === "/";
    return path === p || path.indexOf(p + "/") === 0;
  }

  Array.prototype.forEach.call(navs, function (nav) {
    var items = Array.prototype.slice.call(
      nav.querySelectorAll("a.ox-menu-btn, summary.ox-menu-btn, .ox-menu > button.ox-menu-btn")
    );
    if (!items.length) return;

    /* تبويب شاشة التسجيل (موضوع/مستند/قرار جديد) هو البند الحالي وحده */
    var createTab = nav.querySelector(".nav-create");
    if (createTab) {
      items.forEach(function (el) {
        el.classList.remove("is-active");
        el.removeAttribute("aria-current");
      });
      createTab.classList.add("is-active");
      createTab.setAttribute("aria-current", "page");
      return;
    }

    items.forEach(function (el) {
      el.classList.remove("is-active");
      el.removeAttribute("aria-current");
    });

    var best = null;
    var bestChild = null;
    var bestScore = 0;

    items.forEach(function (el) {
      var score = -1;
      var child = null;

      if (el.tagName === "A") score = scoreLink(el.getAttribute("href"));

      var box = el.tagName === "SUMMARY" || el.tagName === "BUTTON" ? el.parentNode : null;
      if (box) {
        (box.getAttribute("data-nav-prefix") || "").split(/\s+/).forEach(function (pre) {
          if (pre && isPrefix(pre) && pre.length > score) score = pre.length;
        });
        Array.prototype.forEach.call(box.querySelectorAll("a[href]"), function (kid) {
          var s = scoreLink(kid.getAttribute("href"));
          if (s > score) {
            score = s;
            child = kid;
          }
        });
      }

      if (score > bestScore) {
        bestScore = score;
        best = el;
        bestChild = child;
      }
    });

    if (!best) return;
    best.classList.add("is-active");
    best.setAttribute("aria-current", "page");
    if (bestChild) {
      bestChild.classList.add("is-active");
      bestChild.setAttribute("aria-current", "page");
    }
  });
})();

(function () {
  "use strict";

  /* لوحة اختيار خلفية شاشة التطبيقات */
  var btn = document.querySelector("[data-apps-bg-toggle]");
  var pop = document.getElementById("od-bg");
  var err = document.getElementById("od-bg-err");
  var saveUrl = btn ? btn.getAttribute("data-save-url") : "";

  function close() {
    if (!pop) return;
    pop.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  }

  if (btn && pop) {
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      if (!pop.hidden) { close(); return; }
      pop.hidden = false;
      btn.setAttribute("aria-expanded", "true");
    });
    document.addEventListener("click", function (e) {
      if (pop.hidden) return;
      if (!pop.contains(e.target) && !btn.contains(e.target)) close();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !pop.hidden) close();
    });
    pop.addEventListener("click", function (e) {
      var opt = e.target.closest("[data-bg]");
      if (!opt) return;
      var key = opt.getAttribute("data-bg") || "";
      if (key) document.body.setAttribute("data-apps-bg", key);
      else document.body.removeAttribute("data-apps-bg");
      Array.prototype.forEach.call(pop.querySelectorAll("[data-bg]"), function (b) {
        b.classList.toggle("is-on", b === opt);
      });
      if (err) err.hidden = true;
      var csrf = (document.querySelector('meta[name="csrf-token"]') || {}).content || "";
      fetch(saveUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        credentials: "same-origin",
        body: JSON.stringify({ bg: key })
      }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d || !d.ok) throw new Error("save failed");
      }).catch(function () {
        if (err) err.hidden = false;
      });
    });
  }

  /* الساعة والتاريخ والتحية بتوقيت القاهرة */
  var tEl = document.querySelector('[data-ox-clock="time"]');
  if (!tEl) return;
  var hmEl = document.querySelector('[data-ox-clock="hm"]');
  var sfEl = document.querySelector('[data-ox-clock="suffix"]');
  var dEl = document.querySelector('[data-ox-clock="date"]');
  var gEl = document.querySelector('[data-ox-clock="greeting"]');
  var TZ = "Africa/Cairo";
  var MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
  var DAYS = { Sun: "الأحد", Mon: "الاثنين", Tue: "الثلاثاء", Wed: "الأربعاء", Thu: "الخميس", Fri: "الجمعة", Sat: "السبت" };

  function parts(fmt) {
    var out = {};
    fmt.formatToParts(new Date()).forEach(function (p) { out[p.type] = p.value; });
    return out;
  }

  function tick() {
    var t = parts(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }));
    var hour = parseInt(t.hour, 10) % 24;
    var twelve = hour % 12 || 12;
    if (hmEl) hmEl.textContent = twelve + ":" + t.minute;
    if (sfEl) sfEl.textContent = hour < 12 ? "ص" : "م";
    var d = parts(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short", day: "numeric", month: "numeric", year: "numeric" }));
    if (dEl) dEl.textContent = (DAYS[d.weekday] || "") + " " + parseInt(d.day, 10) + " " + MONTHS[parseInt(d.month, 10) - 1] + " " + d.year;
    if (gEl) {
      var name = (gEl.textContent.trim().split(" يا ").pop() || "");
      gEl.textContent = (hour < 12 ? "صباح الخير" : "مساء الخير") + (name ? " يا " + name : "");
    }
  }

  tick();
  setInterval(tick, 30000);
})();

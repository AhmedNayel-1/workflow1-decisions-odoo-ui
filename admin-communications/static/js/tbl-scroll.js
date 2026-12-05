/* تنبيه تمرير أفقي لجدول القرارات: يظهر فقط عندما لا تتسع الأعمدة للبطاقة */
(function () {
  function scroller(w) {
    var inner = w.querySelector('.dataTables_wrapper');
    return inner || w;
  }
  function upd(w) {
    if (!w || !w.classList) return;
    var s = scroller(w);
    var over = s.scrollWidth > s.clientWidth + 2;
    w.classList.toggle('has-x', over);
    var next = w.nextElementSibling;
    if (over) {
      if (!next || !next.classList || !next.classList.contains('tbl-xhint')) {
        var d = document.createElement('div');
        d.className = 'tbl-xhint';
        d.innerHTML = '<span class="ar" aria-hidden="true">\u2194</span> اسحب الجدول أفقياً لرؤية بقية الأعمدة';
        w.parentNode.insertBefore(d, w.nextSibling);
      }
    } else if (next && next.classList && next.classList.contains('tbl-xhint')) {
      next.remove();
    }
  }
  function all() {
    var ws = document.querySelectorAll('.arch .tbl-wrap, .dl-arch .tbl-wrap');
    for (var i = 0; i < ws.length; i++) upd(ws[i]);
  }
  var t = null;
  function later() { clearTimeout(t); t = setTimeout(all, 120); }
  document.addEventListener('DOMContentLoaded', all);
  window.addEventListener('load', all);
  window.addEventListener('resize', later);
  setTimeout(all, 400);
  setTimeout(all, 1200);
})();

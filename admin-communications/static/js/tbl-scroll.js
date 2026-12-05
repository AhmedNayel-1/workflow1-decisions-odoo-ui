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
  /* تجميع أدوات الجدول في سطر واحد وتذييل الترقيم في سطر واحد لتوفير ارتفاع الكارت */
  function group(w) {
    if (!w || !w.querySelector) return;
    var root = w.querySelector('.dataTables_wrapper');
    if (!root) return;
    if (!root.querySelector('.tbl-toolbar')) {
      var btns = root.querySelector('.dt-buttons');
      var len = root.querySelector('.dataTables_length');
      var flt = root.querySelector('.dataTables_filter');
      var tbl = root.querySelector('table');
      if (btns && len && flt && tbl) {
        var bar = document.createElement('div'); bar.className = 'tbl-toolbar';
        var right = document.createElement('div'); right.className = 'tt-right';
        right.appendChild(btns); right.appendChild(len);
        var left = document.createElement('div'); left.className = 'tt-left';
        left.appendChild(flt);
        bar.appendChild(right); bar.appendChild(left);
        root.insertBefore(bar, tbl);
      }
    }
    if (!root.querySelector('.tbl-foot')) {
      var info = root.querySelector('.dataTables_info');
      var pag = root.querySelector('.dataTables_paginate');
      if (info && pag) {
        var foot = document.createElement('div'); foot.className = 'tbl-foot';
        var fr = document.createElement('div'); fr.className = 'tf-right'; fr.appendChild(info);
        var fl = document.createElement('div'); fl.className = 'tf-left'; fl.appendChild(pag);
        foot.appendChild(fr); foot.appendChild(fl);
        root.appendChild(foot);
      }
    }
  }
  function all() {
    var ws = document.querySelectorAll('.arch .tbl-wrap, .dl-arch .tbl-wrap');
    for (var i = 0; i < ws.length; i++) { group(ws[i]); upd(ws[i]); }
  }
  var t = null;
  function later() { clearTimeout(t); t = setTimeout(all, 120); }
  document.addEventListener('DOMContentLoaded', all);
  window.addEventListener('load', all);
  window.addEventListener('resize', later);
  setTimeout(all, 400);
  setTimeout(all, 1200);
})();

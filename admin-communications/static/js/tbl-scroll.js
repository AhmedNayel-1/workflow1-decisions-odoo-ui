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
  /* pin the action columns to the start edge so they never vanish when the panel opens */
  function unpin() {
    var cells = document.querySelectorAll('.dl-pinned');
    for (var i = 0; i < cells.length; i++) {
      cells[i].classList.remove('dl-pinned');
      cells[i].style.left = '';
    }
  }
  function pin() {
    if (window.innerWidth <= 1000) { unpin(); return; }
    var tbls = document.querySelectorAll('.tbl-wrap table');
    for (var t = 0; t < tbls.length; t++) {
      var tbl = tbls[t];
      var head = tbl.tHead && tbl.tHead.rows[0];
      if (!head) continue;
      var idx = [];
      for (var c = 0; c < head.cells.length; c++) {
        if (head.cells[c].className.indexOf('dl-pin') !== -1) idx.push(c);
      }
      if (!idx.length) continue;
      var off = 0;
      for (var i = idx.length - 1; i >= 0; i--) {
        var ci = idx[i];
        var cell = head.cells[ci];
        if (!cell) continue;
        var w = cell.getBoundingClientRect().width;
        cell.classList.add('dl-pinned');
        cell.style.left = off + 'px';
        var body = tbl.tBodies[0];
        if (body) {
          for (var r = 0; r < body.rows.length; r++) {
            var tc = body.rows[r].cells[ci];
            if (tc) { tc.classList.add('dl-pinned'); tc.style.left = off + 'px'; }
          }
        }
        off += w;
      }
    }
  }
  function all() {
    var ws = document.querySelectorAll('.arch .tbl-wrap, .dl-arch .tbl-wrap');
    for (var i = 0; i < ws.length; i++) { group(ws[i]); upd(ws[i]); }
    pin();
  }
  var t = null;
  function later() { clearTimeout(t); t = setTimeout(all, 120); }
  document.addEventListener('DOMContentLoaded', all);
  window.addEventListener('load', all);
  window.addEventListener('resize', later);
  setTimeout(all, 400);
  setTimeout(all, 1200);
  document.addEventListener('click', function () { setTimeout(pin, 60); }, true);
})();

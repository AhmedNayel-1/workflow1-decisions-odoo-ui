/* قائمة الموظفين أثناء الكتابة في مربع بحث قرارات الموظفين: رقم - اسم - وظيفة، عدد النتائج، سطر أزرق، اختيار = قرارات هذا الموظف */
(function () {
  var C = window.US_EMPDD; if (!C) return;
  var input = document.querySelector('#us-form input[name=q]'); if (!input) return;
  var host = input.closest('.search-in') || input.parentNode;
  var dd = document.createElement('div'); dd.className = 'emp-dd'; dd.hidden = true; dd.setAttribute('role', 'listbox');
  var head = document.createElement('div'); head.className = 'emp-dd-h';
  var ul = document.createElement('ul'); dd.appendChild(head); dd.appendChild(ul); host.appendChild(dd);
  var rows = [], cur = -1, seq = 0, timer = null, lastQ = null;
  function esc(v) { var d = document.createElement('div'); d.textContent = v == null ? '' : String(v); return d.innerHTML; }
  function draw(total) {
    head.textContent = total + ' موظف';
    ul.innerHTML = rows.map(function (r, i) {
      return '<li role="option" data-i="' + i + '"' + (i === cur ? ' class="on"' : '') + '>' + esc(r.id) + ' - ' + esc(r.name) + ' - ' + esc(r.job_name || '—') + '</li>';
    }).join('') || '<li class="none">لا يوجد موظف بهذا الاسم</li>';
    dd.hidden = false;
  }
  function pick(i) { var r = rows[i]; if (!r) return; location.href = '?scope=employees&q=' + encodeURIComponent(r.id); }
  function go(q) {
    var my = ++seq;
    fetch(C.api + '?all=1&limit=30&offset=0&q=' + encodeURIComponent(q), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
        if (my !== seq) return; rows = d.results || []; cur = rows.length ? 0 : -1; draw(d.total || 0);
      }).catch(function () { if (my === seq) dd.hidden = true; });
  }
  input.addEventListener('input', function () {
    clearTimeout(timer); var v = input.value.trim();
    if (!v) { seq++; dd.hidden = true; lastQ = null; return; }
    timer = setTimeout(function () { lastQ = v; go(v); }, 200);
  });
  input.addEventListener('keydown', function (e) {
    if (dd.hidden) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); if (!rows.length) return;
      cur = e.key === 'ArrowDown' ? Math.min(rows.length - 1, cur + 1) : Math.max(0, cur - 1);
      [].forEach.call(ul.children, function (li, i) { li.classList.toggle('on', i === cur); });
      var on = ul.children[cur]; if (on && on.scrollIntoView) on.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter' && cur >= 0 && e.target === input && rows.length) { e.preventDefault(); pick(cur); }
    else if (e.key === 'Escape') dd.hidden = true;
  });
  ul.addEventListener('mousedown', function (e) { var li = e.target.closest('li[data-i]'); if (li) { e.preventDefault(); pick(+li.dataset.i); } });
  document.addEventListener('click', function (e) { if (!host.contains(e.target)) dd.hidden = true; });
})();

/* نطاق الموظفين في البحث الموحد: النتائج تُجلب من api أثناء الكتابة (بدون زر بحث).
   Enter وزر البحث يعملان كما كانا، ورابط الصفحة (scope و q) يتحدث أثناء الكتابة. */
(function () {
  var C = window.US_EMP; if (!C) return;
  var tb = document.querySelector('.tbl tbody'), tpl = document.getElementById('emp-row-tpl').innerHTML;
  var input = document.querySelector('#us-form input[name=q]'), totalEl = document.getElementById('us-total'), qlab = document.getElementById('us-qlabel');
  var timer = null, seq = 0, state = { q: C.q, offset: 0, total: 0 }, more = null;
  function esc(v) { var d = document.createElement('div'); d.textContent = v == null ? '' : String(v); return d.innerHTML; }
  function row(e) {
    var h = tpl.replace('__ID__', esc(e.id)).replace('__ID__', esc(e.id)).replace('__NAME__', esc(e.name)).replace('__JOB__', esc(e.job_name || '—')).replace('__MGAL__', esc(e.mgal || ''));
    return e.grade ? h.replace('__GRADE__', esc(e.grade)) : h.replace(' / __GRADE__', '');
  }
  function msg(t) { tb.innerHTML = '<tr id="emp-state"><td colspan="5" class="muted">' + t + '</td></tr>'; }
  function setMore() {
    if (more) { more.remove(); more = null; }
    if (state.offset < state.total && state.live) {
      more = document.createElement('div'); more.style.cssText = 'text-align:center;padding:12px';
      more.innerHTML = '<button type="button" class="btn sm">عرض المزيد (' + (state.total - state.offset) + ' آخرون)</button>';
      more.firstChild.addEventListener('click', function () { load(false); });
      tb.closest('.tbl-wrap').after(more);
    }
  }
  function updateMeta() {
    if (totalEl) totalEl.textContent = state.total + ' نتيجة';
    if (qlab) qlab.textContent = '';
    if (qlab && state.q) qlab.textContent = 'عن «' + state.q + '»';
    document.querySelectorAll('.us-actions a[href*="export="]').forEach(function (a) {
      var u = new URL(a.getAttribute('href'), location.href); u.searchParams.set('q', state.q); u.searchParams.set('scope', 'employees'); u.searchParams.delete('page'); a.setAttribute('href', u.search);
    });
  }
  function load(reset) {
    var q = state.q;
    if (reset) { state.offset = reset === 'keep' ? C.start : 0; }
    if (!q) { seq++; state.total = 0; state.offset = 0; msg('اكتب اسم الموظف أو رقمه (أو جزءاً منه) وستظهر النتائج أثناء الكتابة'); setMore(); updateMeta(); return; }
    var my = ++seq;
    fetch(C.api + '?all=1&limit=' + C.per + '&offset=' + state.offset + '&q=' + encodeURIComponent(q), { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        if (my !== seq) return;
        var rs = d.results || [];
        if (reset) tb.innerHTML = '';
        var st = document.getElementById('emp-state'); if (st) st.remove();
        state.total = d.total || 0;
        if (!rs.length && reset) { msg('لا يوجد موظف بهذا الاسم'); }
        else tb.insertAdjacentHTML('beforeend', rs.map(row).join(''));
        state.offset += rs.length; setMore(); updateMeta();
      }).catch(function () { if (my === seq && reset) msg('تعذر تحميل النتائج، أعد المحاولة'); });
  }
  // أول تحميل: الصفحة المطلوبة في الرابط (ترقيم الخادم)
  load('keep');
  if (input) input.addEventListener('input', function () {
    clearTimeout(timer); var v = input.value.trim();
    timer = setTimeout(function () {
      if (v === state.q && state.live) return;
      state.q = v; state.live = true; C.start = 0;
      var pg = document.querySelector('.pager'); if (pg) pg.style.display = 'none';
      var u = new URL(location.href); u.searchParams.set('scope', 'employees'); if (v) u.searchParams.set('q', v); else u.searchParams.delete('q'); u.searchParams.delete('page');
      history.replaceState(null, '', u.pathname + u.search);
      load(true);
    }, 250);
  });
})();

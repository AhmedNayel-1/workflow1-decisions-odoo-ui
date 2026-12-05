/* منتقي الموظفين: بحث أثناء الكتابة من api، مع نفس شكل "صندوقين" ونقل المحدد.
   الاختيار الفعلي يُرسل في <select name="emp_in" multiple> المخفي كما كان. */
(function () {
  function init() {
    var root = document.querySelector('[data-dual="emp_in"][data-ajax]');
    if (!root) return;
    var sel = root.querySelector('select'), url = root.dataset.ajax, sectors = root.dataset.sectors || '', lab = root.dataset.label;
    var PAGE = 50, cache = {}, hi = { A: {}, S: {} }, state = { q: '', offset: 0, more: false, total: 0, busy: false, rows: [], seq: 0 }, timer = null;
    function mk(title) { var b = document.createElement('div'); b.className = 'of-box'; b.innerHTML = '<h4><span>' + title + '</span><small></small></h4><input type="search" placeholder="اكتب اسم الموظف أو رقمه..." aria-label="بحث"><ul></ul>'; return b; }
    var A = mk('المتاحون'), S = mk('المختارون'); A.classList.add('of-a'); S.classList.add('of-s');
    var btn = document.createElement('div'); btn.className = 'of-btns';
    btn.innerHTML = '<button type="button" data-a="all" title="نقل الكل (المعروض)">&laquo;</button><button type="button" data-a="add" title="نقل المحدد">&lsaquo;</button><button type="button" data-a="rem" title="إرجاع المحدد">&rsaquo;</button><button type="button" data-a="none" title="إرجاع الكل (المعروض)">&raquo;</button>';
    root.appendChild(A); root.appendChild(btn); root.appendChild(S);
    var aUl = A.querySelector('ul'), sUl = S.querySelector('ul');
    function label(o) { return o.id + ' - ' + o.name + ' - ' + (o.mgal || ''); }
    [].forEach.call(sel.options, function (o) { cache[o.value] = o.text; });
    function chosen() { return [].filter.call(sel.options, function (o) { return o.selected; }); }
    function nz(t) { return String(t || '').toLowerCase().replace(/[\u064B-\u0652\u0640]/g, '').replace(/[أإآٱ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه'); }
    function li(v, text, key, on) {
      var e = document.createElement('li'); e.textContent = text; e.dataset.v = v; if (hi[key][v]) e.className = 'on';
      e.addEventListener('click', function () { hi[key][v] = !hi[key][v]; e.classList.toggle('on'); });
      e.addEventListener('dblclick', function () { move([v], key === 'A'); });
      return e;
    }
    function drawS() {
      var q = nz(S.querySelector('input').value).split(/\s+/).filter(Boolean), ch = chosen();
      var hit = ch.filter(function (o) { var t = nz(o.text); return q.every(function (w) { return t.indexOf(w) > -1; }); });
      sUl.innerHTML = '';
      hit.forEach(function (o) { sUl.appendChild(li(o.value, o.text, 'S')); });
      if (!hit.length) { var n = document.createElement('li'); n.className = 'none'; n.textContent = 'لم يتم اختيار أحد'; sUl.appendChild(n); }
      S.querySelector('small').textContent = ch.length + ' ' + lab;
      return hit.map(function (o) { return o.value; });
    }
    function shownA() { return state.rows.filter(function (r) { return !isSel(r.id); }); }
    function isSel(id) { var o = sel.querySelector('option[value="' + id + '"]'); return !!(o && o.selected); }
    function drawA() {
      aUl.innerHTML = '';
      var rows = shownA();
      rows.forEach(function (r) { aUl.appendChild(li(r.id, label(r), 'A')); });
      if (!rows.length && !state.busy) { var n = document.createElement('li'); n.className = 'none'; n.textContent = state.q ? 'لا توجد نتائج مطابقة' : 'لا يوجد متاحون'; aUl.appendChild(n); }
      if (state.more) { var m = document.createElement('li'); m.className = 'none'; m.style.cursor = 'pointer'; m.textContent = state.busy ? 'جاري التحميل...' : 'عرض المزيد (' + (state.total - state.rows.length) + ' آخرون)'; m.addEventListener('click', function () { load(false); }); aUl.appendChild(m); }
      else if (state.busy) { var b = document.createElement('li'); b.className = 'none'; b.textContent = 'جاري التحميل...'; aUl.appendChild(b); }
      A.querySelector('small').textContent = state.total + ' ' + lab;
    }
    function load(reset) {
      if (reset) { state.offset = 0; state.rows = []; state.more = false; }
      var my = ++state.seq; state.busy = true; drawA();
      var u = url + '?all=1&limit=' + PAGE + '&offset=' + state.offset + '&sector=' + encodeURIComponent(sectors) + '&q=' + encodeURIComponent(state.q);
      fetch(u, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        if (my !== state.seq) return;
        (d.results || []).forEach(function (r) { cache[r.id] = label(r); state.rows.push(r); });
        state.offset += (d.results || []).length; state.more = !!d.has_more; state.total = d.total || 0; state.busy = false; drawA();
      }).catch(function () {
        if (my !== state.seq) return;
        state.busy = false; aUl.innerHTML = '';
        var n = document.createElement('li'); n.className = 'none'; n.textContent = 'تعذر تحميل القائمة، حاول مرة أخرى'; aUl.appendChild(n);
      });
    }
    function move(ids, toSel) {
      ids.forEach(function (v) {
        var o = sel.querySelector('option[value="' + v + '"]');
        if (toSel) { if (!o) { o = document.createElement('option'); o.value = v; o.text = cache[v] || v; sel.appendChild(o); } o.selected = true; }
        else if (o) { o.selected = false; }
        hi.A[v] = false; hi.S[v] = false;
      });
      drawS(); drawA();
    }
    A.querySelector('input').addEventListener('input', function () { clearTimeout(timer); var v = this.value.trim(); timer = setTimeout(function () { state.q = v; load(true); }, 250); });
    S.querySelector('input').addEventListener('input', drawS);
    // لوحة المفاتيح: أسهم أعلى/أسفل تنقل التحديد في القائمة، Enter ينقل المحدد (أو السطر الحالي)
    function kb(box, key, ul) {
      box.querySelector('input').addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && e.key !== 'Enter') return;
        var items = [].slice.call(ul.querySelectorAll('li[data-v]')); if (!items.length) return;
        var cur = ul.querySelector('li.cur'), i = items.indexOf(cur);
        if (e.key === 'Enter') {
          e.preventDefault();
          var ids = items.filter(function (x) { return hi[key][x.dataset.v]; }).map(function (x) { return x.dataset.v; });
          if (!ids.length && cur) ids = [cur.dataset.v];
          if (ids.length) move(ids, key === 'A');
          return;
        }
        e.preventDefault();
        i = e.key === 'ArrowDown' ? Math.min(items.length - 1, i + 1) : Math.max(0, i < 0 ? 0 : i - 1);
        if (cur) cur.classList.remove('cur');
        items[i].classList.add('cur'); items[i].scrollIntoView({ block: 'nearest' });
      });
    }
    kb(A, 'A', aUl); kb(S, 'S', sUl);
    btn.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; var a = b.dataset.a;
      if (a === 'all') move(shownA().map(function (r) { return String(r.id); }), true);
      else if (a === 'none') move(drawS(), false);
      else if (a === 'add') move(shownA().map(function (r) { return String(r.id); }).filter(function (v) { return hi.A[v]; }), true);
      else if (a === 'rem') move(drawS().filter(function (v) { return hi.S[v]; }), false);
    });
    drawS(); load(true);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

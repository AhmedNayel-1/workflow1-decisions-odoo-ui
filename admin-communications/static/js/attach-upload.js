/* قسم المرفقات الموحّد: يعمل تلقائيا على كل .pf-wrap في الصفحة */
(function () {
  'use strict';
  var MAXH = '46vh';

  function kindOf(f) {
    var t = (f.type || '').toLowerCase(), n = (f.name || '').toLowerCase();
    if (t.indexOf('pdf') >= 0 || /\.pdf$/.test(n)) return 'pdf';
    if (t.indexOf('image') >= 0 || /\.(png|jpe?g|gif|webp|bmp)$/.test(n)) return 'image';
    if (/\.(docx?|rtf|odt)$/.test(n)) return 'word';
    if (/\.(xlsx?|csv|ods)$/.test(n)) return 'excel';
    if (/\.(pptx?|odp)$/.test(n)) return 'ppt';
    if (/\.(zip|rar|7z)$/.test(n)) return 'zip';
    return 'other';
  }
  function extOf(name) {
    var m = /\.([a-z0-9]{1,5})$/i.exec(name || '');
    return m ? m[1].toUpperCase() : 'ملف';
  }
  function bytes(n) {
    if (n < 1024) return n + ' بايت';
    if (n < 1048576) return (n / 1024).toFixed(0) + ' ك.ب';
    return (n / 1048576).toFixed(1) + ' م.ب';
  }

  function init(wrap) {
    if (wrap.dataset.pfReady) return;
    wrap.dataset.pfReady = '1';
    var fi = wrap.querySelector('input[type=file]');
    if (!fi) return;
    var pick = wrap.querySelector('[data-pf-pick]'),
        scan = wrap.querySelector('[data-pf-scan]'),
        msg = wrap.querySelector('[data-pf-msg]'),
        ths = wrap.querySelector('[data-pf-thumbs]'),
        big = wrap.querySelector('[data-pf-big]'),
        body = wrap.querySelector('[data-pf-body]'),
        nm = wrap.querySelector('[data-pf-name]'),
        dl = wrap.querySelector('[data-pf-dl]'),
        pr = wrap.querySelector('[data-pf-print]'),
        hint = wrap.querySelector('[data-pf-hint]');
    var SCAN = (wrap.getAttribute('data-scan-url') || 'http://127.0.0.1:8767').replace(/\/+$/, '');
    var APP = wrap.getAttribute('data-scan-dl') || '/archive/scanner-app/';
    var urls = [], cur = 0;

    function say(t, k) { if (!msg) return; msg.hidden = false; msg.className = 'pf-msg ' + (k || ''); msg.textContent = t; }
    function clearSay() { if (msg) { msg.hidden = true; msg.textContent = ''; msg.className = 'pf-msg'; } }
    function files() { return [].slice.call(fi.files || []); }

    function show(i) {
      var f = files()[i];
      if (!f || !big || !body) { if (big) big.hidden = true; return; }
      cur = i;
      var k = kindOf(f);
      var u = urls[i] || (urls[i] = URL.createObjectURL(f));
      big.hidden = false;
      big.setAttribute('data-pv-name', f.name); big.setAttribute('data-pv-url', u);
      big.setAttribute('data-pv-dl', u); big.setAttribute('data-pv-page', u);
      big.setAttribute('data-pv-kind', k === 'image' ? 'image' : (k === 'pdf' ? 'pdf' : 'other'));
      if (nm) { nm.textContent = ''; var b1 = document.createElement('bdi'); b1.textContent = f.name; var b2 = document.createElement('bdi'); b2.textContent = '  ·  ' + bytes(f.size); nm.appendChild(b1); nm.appendChild(b2); }
      if (dl) { dl.href = u; dl.setAttribute('download', f.name); }
      body.innerHTML = '';
      if (k === 'image') {
        var im = document.createElement('img'); im.src = u; im.alt = f.name; body.appendChild(im);
      } else if (k === 'pdf') {
        var fr = document.createElement('iframe'); fr.src = u + '#page=1&view=FitH'; fr.title = f.name; body.appendChild(fr);
      } else {
        var d = document.createElement('div');
        d.style.cssText = 'padding:26px 12px;color:#6b7280;font-size:13px;text-align:center';
        d.textContent = 'لا تتوفر معاينة مباشرة لهذا النوع — يمكنك تنزيله أو طباعته.';
        body.appendChild(d);
      }
      [].forEach.call(ths ? ths.children : [], function (el, j) { el.classList.toggle('on', j === i); });
    }

    function draw() {
      urls.forEach(function (u) { URL.revokeObjectURL(u); }); urls = [];
      var list = files();
      if (ths) {
        ths.innerHTML = '';
        ths.hidden = !list.length;
        list.forEach(function (f, i) {
          var b = document.createElement('button');
          b.type = 'button'; b.className = 'pf-t'; b.title = f.name + ' — ' + bytes(f.size);
          var k = kindOf(f);
          if (k === 'image') {
            var im = document.createElement('img');
            im.src = URL.createObjectURL(f); im.alt = f.name; im.onload = function () { URL.revokeObjectURL(im.src); };
            b.appendChild(im);
          } else {
            var s = document.createElement('span');
            s.className = k === 'pdf' ? 'pdf' : (k === 'word' ? 'word' : (k === 'excel' ? 'excel' : (k === 'ppt' ? 'ppt' : (k === 'zip' ? 'zip' : ''))));
            s.textContent = k === 'pdf' ? 'PDF' : extOf(f.name);
            b.appendChild(s);
          }
          var x = document.createElement('button');
          x.type = 'button'; x.className = 'pf-x'; x.textContent = '\u00d7'; x.title = 'إزالة الملف';
          x.addEventListener('click', function (e) {
            e.preventDefault(); e.stopPropagation();
            var dt = new DataTransfer();
            list.forEach(function (g, j) { if (j !== i) dt.items.add(g); });
            fi.files = dt.files;
            fi.dispatchEvent(new Event('change', { bubbles: true }));
          });
          b.appendChild(x);
          b.addEventListener('click', function (e) { e.preventDefault(); show(i); });
          ths.appendChild(b);
        });
      }
      if (hint) hint.textContent = list.length ? ('تم اختيار ' + list.length + (list.length === 1 ? ' ملف' : ' ملفات') + ' — تُحفظ مع الحفظ فقط') : 'لم يتم اختيار ملفات';
      if (list.length) { if (cur >= list.length) cur = 0; show(cur); } else if (big) { big.hidden = true; }
    }

    function setFiles(list) {
      var dt = new DataTransfer();
      list.forEach(function (f) { dt.items.add(f); });
      fi.files = dt.files;
      fi.dispatchEvent(new Event('change', { bubbles: true }));
      draw();
    }

    if (pick) pick.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); fi.click(); });

    /* ملف مطلوب: نمنع الحفظ برسالة داخل القسم بدل required على حقل مخفي */
    if (wrap.getAttribute('data-pf-required')) {
      var form = fi.form || wrap.closest('form');
      if (form) form.addEventListener('submit', function (e) {
        if (!files().length) {
          e.preventDefault();
          say('هذا الحقل مطلوب: اختر ملفاً من الجهاز أو اسحب صورة من الاسكانر.', 'err');
          if (pick) pick.focus();
        }
      });
    }
    fi.addEventListener('change', function () { clearSay(); draw(); });

    if (pr) pr.addEventListener('click', function () {
      var src = (big && big.getAttribute('data-pv-url')) || '';
      if (!src) return;
      var k = (big.getAttribute('data-pv-kind') || '').toLowerCase();
      var w = window.open('', '_blank');
      if (!w) return;
      if (k === 'image') {
        w.document.write('<!DOCTYPE html><html dir="rtl"><head><meta charset="utf-8"><style>@page{margin:10mm}html,body{margin:0}img{max-width:100%;max-height:100vh;display:block;margin:0 auto}</style></head><body><img src="' + src + '" onload="window.focus();window.print();window.close();"></body></html>');
        w.document.close();
      } else {
        w.location.href = src;
        var t = 0, iv = setInterval(function () { t++; try { w.focus(); w.print(); clearInterval(iv); } catch (err) { if (t > 6) clearInterval(iv); } }, 700);
      }
    });

    /* السحب والإفلات على البطاقة كلها */
    var drop = wrap.closest('[data-pf-drop]') || wrap;
    ['dragenter', 'dragover'].forEach(function (t) {
      drop.addEventListener(t, function (e) { e.preventDefault(); wrap.classList.add('pf-drag'); });
    });
    ['dragleave', 'dragend'].forEach(function (t) {
      drop.addEventListener(t, function (e) { if (t === 'dragleave' && drop.contains(e.relatedTarget)) return; wrap.classList.remove('pf-drag'); });
    });
    drop.addEventListener('drop', function (e) {
      e.preventDefault(); wrap.classList.remove('pf-drag');
      var f = e.dataTransfer && e.dataTransfer.files;
      if (!f || !f.length) return;
      setFiles(files().concat([].slice.call(f)));
    });

    /* الاسكانر: نفس عقد صفحة تفاصيل القرار */
    if (scan) scan.addEventListener('click', function () {
      scan.disabled = true; say('جارٍ الاتصال بخدمة الاسكانر على جهازك…', 'busy');
      var ctl = window.AbortController ? new AbortController() : null;
      var timer = setTimeout(function () { if (ctl) { try { ctl.abort(); } catch (e) {} } }, 4000);
      var down = false;
      function fail() {
        if (down) return; down = true; clearTimeout(timer); scan.disabled = false;
        if (!msg) return;
        msg.hidden = false; msg.className = 'pf-msg err';
        msg.innerHTML = 'خدمة الاسكانر غير متاحة على هذا الجهاز. ' +
          (APP ? '<a href="' + APP + '" download>تحميل برنامج الاسكانر</a> وشغّله مرة واحدة، ' : '') +
          'أو استخدم رفع من الجهاز.';
      }
      fetch(SCAN + '/health', { mode: 'cors', signal: ctl ? ctl.signal : undefined })
        .then(function (r) { return r.json(); })
        .then(function (h) {
          clearTimeout(timer);
          if (!h || h.ok === false) throw new Error('down');
          say('جارٍ سحب الصفحات من الاسكانر…', 'busy');
          var dev = (h.devices && h.devices.length) ? h.devices[0].id : '';
          return fetch(SCAN + '/scan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ device: dev, source: 'flatbed', format: 'pdf' }) });
        })
        .then(function (r) { if (!r.ok) throw new Error('scan'); return r.blob(); })
        .then(function (bl) {
          down = true; scan.disabled = false;
          var name = 'scan_' + Date.now() + (bl.type === 'application/pdf' ? '.pdf' : '.png');
          var f = new File([bl], name, { type: bl.type || 'image/png' });
          setFiles(files().concat([f]));
          say('تم سحب الصفحة، وهي محفوظة كمرفق معلّق حتى تضغط حفظ.', 'ok');
        })
        .catch(fail);
    });

    draw();
  }

  /* ترقية أي حقل ملف عادي إلى قسم المرفقات الموحّد (data-pf-auto) */
  function upgrade(fi) {
    if (fi.dataset.pfReady) return;
    fi.dataset.pfReady = '1';
    var lab = fi.closest('label');
    var host = lab || fi;
    var wrap = document.createElement('div');
    wrap.className = 'pf-wrap'; wrap.setAttribute('data-pf', '');
    wrap.setAttribute('data-scan-url', fi.getAttribute('data-scan-url') || '');
    wrap.setAttribute('data-scan-dl', fi.getAttribute('data-scan-dl') || '');
    if (fi.required || fi.getAttribute('data-pf-req')) { fi.removeAttribute('required'); wrap.setAttribute('data-pf-required', '1'); }
    var row = document.createElement('div'); row.className = 'pf-row';
    var pick = document.createElement('button');
    pick.type = 'button'; pick.className = 'pf-btn'; pick.setAttribute('data-pf-pick', '');
    pick.textContent = 'رفع من الجهاز';
    row.appendChild(pick);
    if (!fi.hasAttribute('data-no-scan')) {
      var sc = document.createElement('button');
      sc.type = 'button'; sc.className = 'pf-btn'; sc.setAttribute('data-pf-scan', '');
      sc.textContent = 'سحب من الاسكانر';
      row.appendChild(sc);
    }
    fi.classList.add('pf-file');
    row.appendChild(fi);
    wrap.appendChild(row);
    var msg = document.createElement('div'); msg.className = 'pf-msg'; msg.setAttribute('data-pf-msg', ''); msg.hidden = true; wrap.appendChild(msg);
    var th = document.createElement('div'); th.className = 'pf-th'; th.setAttribute('data-pf-thumbs', ''); th.hidden = true; wrap.appendChild(th);
    var big = document.createElement('div'); big.className = 'pf-big'; big.setAttribute('data-pf-big', ''); big.hidden = true;
    big.setAttribute('data-pv', ''); big.setAttribute('data-pv-name', ''); big.setAttribute('data-pv-url', '');
    big.setAttribute('data-pv-dl', ''); big.setAttribute('data-pv-page', ''); big.setAttribute('data-pv-kind', '');
    var body = document.createElement('div'); body.className = 'pf-big-body'; body.setAttribute('data-pf-body', ''); big.appendChild(body);
    var acts = document.createElement('div'); acts.className = 'pf-big-actions';
    var nm = document.createElement('span'); nm.className = 'pf-name'; nm.setAttribute('data-pf-name', ''); acts.appendChild(nm);
    var btns = document.createElement('span'); btns.className = 'pf-btns';
    var pv = document.createElement('button'); pv.type = 'button'; pv.className = 'pf-btn sm'; pv.setAttribute('data-pv-btn', ''); pv.textContent = 'معاينة'; btns.appendChild(pv);
    var dl = document.createElement('a'); dl.className = 'pf-btn sm'; dl.setAttribute('data-pf-dl', ''); dl.href = '#'; dl.setAttribute('download', ''); dl.textContent = 'تنزيل'; btns.appendChild(dl);
    var pr = document.createElement('button'); pr.type = 'button'; pr.className = 'pf-btn sm'; pr.setAttribute('data-pf-print', ''); pr.textContent = 'طباعة'; btns.appendChild(pr);
    acts.appendChild(btns); big.appendChild(acts); wrap.appendChild(big);
    wrap.classList.add('pf-full');
    if (lab) { [].forEach.call(lab.querySelectorAll('small'), function (x) { x.hidden = true; }); }
    if (lab && !lab.querySelector('input,select,textarea')) { lab.style.display = 'none'; }
    host.parentNode.insertBefore(wrap, host.nextSibling);
    init(wrap);
  }

  function initAll() {
    [].forEach.call(document.querySelectorAll('input[type=file][data-pf-auto]'), upgrade);
    [].forEach.call(document.querySelectorAll('.pf-wrap[data-pf]'), init);
  }

  /* تنبيه قبل مغادرة الصفحة وفيه مرفقات لم تُحفظ */
  window.addEventListener('beforeunload', function (e) {
    var n = 0;
    [].forEach.call(document.querySelectorAll('.pf-wrap[data-pf]'), function (w) {
      var i = w.querySelector('input[type=file]');
      if (i && i.files) n += i.files.length;
    });
    if (n > 0) {
      e.preventDefault();
      e.returnValue = 'لديك ' + n + ' مرفق لم يُحفظ بعد.';
      return e.returnValue;
    }
  });

  window.PFAttach = { init: init, initAll: initAll };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initAll);
  else initAll();
})();

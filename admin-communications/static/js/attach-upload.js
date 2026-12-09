/* قسم المرفقات الموحّد: صف أزرار + شريط مصغّرات، والنقر على مصغّرة يفتح نافذة المعاينة */
(function () {
  'use strict';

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
  /* شريحة نوع الملف (تُستعمل عند تعذر المعاينة أو لنوع غير مصوّر) */
  function chip(k, name) {
    var s = document.createElement('span');
    s.className = k === 'pdf' ? 'pdf' : (k === 'word' ? 'word' : (k === 'excel' ? 'excel' : (k === 'ppt' ? 'ppt' : (k === 'zip' ? 'zip' : ''))));
    s.textContent = k === 'pdf' ? 'PDF' : extOf(name);
    return s;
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
        hint = wrap.querySelector('[data-pf-hint]');
    var SCAN = (wrap.getAttribute('data-scan-url') || 'http://127.0.0.1:8767').replace(/\/+$/, '');
    var APP = wrap.getAttribute('data-scan-dl') || '/archive/scanner-app/';
    var urls = [];

    function say(t, k) { if (!msg) return; msg.hidden = false; msg.className = 'pf-msg ' + (k || ''); msg.textContent = t; }
    function clearSay() { if (msg) { msg.hidden = true; msg.textContent = ''; msg.className = 'pf-msg'; } }
    function files() { return [].slice.call(fi.files || []); }

    /* شريط المصغّرات: كل مصغّرة تحمل بيانات المعاينة، والنقر عليها يفتح نافذة المعاينة العامة */
    function draw() {
      urls.forEach(function (u) { URL.revokeObjectURL(u); }); urls = [];
      var list = files();
      if (ths) {
        ths.innerHTML = '';
        ths.hidden = !list.length;
        list.forEach(function (f, i) {
          var u = URL.createObjectURL(f); urls.push(u);
          var k = kindOf(f);
          var b = document.createElement('button');
          b.type = 'button'; b.className = 'pf-t'; b.title = f.name + ' — ' + bytes(f.size);
          b.setAttribute('data-pv', '');
          b.setAttribute('data-pv-name', f.name);
          b.setAttribute('data-pv-url', u);
          b.setAttribute('data-pv-dl', u);
          b.setAttribute('data-pv-page', u);
          b.setAttribute('data-pv-kind', k === 'image' ? 'image' : (k === 'pdf' ? 'pdf' : 'other'));
          if (k === 'image') {
            var im = document.createElement('img');
            im.src = u; im.alt = f.name;
            /* لا تظهر أيقونة صورة مكسورة: لو فشل فك الصورة نعود لشريحة النوع */
            im.onerror = function () { var c = chip(k, f.name); if (im.parentNode) im.parentNode.replaceChild(c, im); };
            b.appendChild(im);
          } else {
            var s = chip(k, f.name);
            if (k === 'pdf') s.setAttribute('data-pdf', u);   /* pdf.js يرسم الصفحة الأولى مكان الشريحة */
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
          ths.appendChild(b);
        });
        [].forEach.call(ths.children, function (el, i) { el.classList.toggle('on', i === 0); });
        /* مصغّرات PDF: الصفحة الأولى كصورة (المكتبة موجودة في الصفحات التي تضبط LITE_PDFJS) */
        if (window.liteScanPdfThumbs) { try { window.liteScanPdfThumbs(ths); } catch (e) {} }
      }
      if (hint) hint.textContent = list.length ? ('تم اختيار ' + list.length + (list.length === 1 ? ' ملف' : ' ملفات') + ' — تُحفظ مع الحفظ فقط') : 'لم يتم اختيار ملفات';
    }

    function setFiles(list) {
      var dt = new DataTransfer();
      list.forEach(function (f) { dt.items.add(f); });
      fi.files = dt.files;
      fi.dispatchEvent(new Event('change', { bubbles: true }));
      draw();
    }

    if (pick) pick.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); fi.click(); });
    fi.addEventListener('change', function () { clearSay(); draw(); });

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

    /* السحب والإفلات على القسم */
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
      function fail(e) {
        if (down) return; down = true; clearTimeout(timer); scan.disabled = false;
        if (!msg) return;
        var why = (e && e.message) ? (' <small>(' + e.message + ')</small>') : '';
        msg.hidden = false; msg.className = 'pf-msg err';
        msg.innerHTML = 'تعذر الاتصال بخدمة الاسكانر على جهازك. ' +
          '<a href="' + SCAN + '/health" target="_blank" rel="noopener">افتح /health للتأكد</a>. ' +
          (APP ? '<a href="' + APP + '" download>تحميل برنامج الاسكانر</a> (شغّله مرة واحدة)، ' : '') +
          'أو استخدم رفع من الجهاز. ' +
          ' لو ظهرت رسالة عن مكوّنات Windows ناقصة فثبّت حزمة VC++ 2015-2019 ' + '<a href="https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist" target="_blank" rel="noopener">من هنا</a>' + '، وعلى ويندوز 7 تأكد من SP1.' + why;
      }
      fetch(SCAN + '/health', { mode: 'cors', signal: ctl ? ctl.signal : undefined })
        .then(function (r) { return r.json(); })
        .then(function (h) {
          clearTimeout(timer);
          if (!h || typeof h !== 'object') throw new Error('الخدمة ردّت برد غير مفهوم');
          var devs = h.devices || [];
          /* الخدمة ردّت، لكن قراءة الاسكانر فشلت: نقول السبب ولا نقول إنها غير متاحة */
          if (h.ok === false || h.ready === false) {
            scan.disabled = false;
            say('خدمة الاسكانر تعمل على جهازك، لكن قراءة الاسكانر فشلت: ' +
                (h.error || 'خطأ غير معروف') + '. وصّل الاسكانر ثم أعد المحاولة. ' +
                ' لو ظهرت رسالة عن مكوّنات Windows ناقصة فثبّت حزمة VC++ 2015-2019 ' + '<a href="https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist" target="_blank" rel="noopener">من هنا</a>' + '، وعلى ويندوز 7 تأكد من SP1.', 'err');
            return;
          }
          if (!devs.length) {
            scan.disabled = false;
            /* الخدمة شغالة وويندوز مش شايف اسكانر: نسأل /diagnose عن السبب
               (خدمة WIA واقفة؟ تعريف TWAIN فقط؟) بدل رسالة عامة. */
            say('خدمة الاسكانر شغالة على جهازك، لكن ويندوز مش شايف أي اسكانر. جارٍ التشخيص…', 'busy');
            fetch(SCAN + '/diagnose', { mode: 'cors' })
              .then(function (r) { return r.json(); })
              .then(function (d) {
                var sum = d && d.diagnose && d.diagnose.summary;
                say('خدمة الاسكانر شغالة على جهازك، لكن ويندوز مش شايف أي اسكانر. ' +
                    (sum || 'اتأكد إن الاسكانر موصول بكابل USB ومشغّل، وظاهر في «الأجهزة والطابعات».') +
                    ' <a href="' + SCAN + '/diagnose" target="_blank" rel="noopener">تفاصيل التشخيص</a>', 'err');
              })
              .catch(function () {
                say('خدمة الاسكانر شغالة على جهازك، لكن ويندوز مش شايف أي اسكانر. اتأكد إنه موصول بكابل USB ومشغّل، وظاهر في «الأجهزة والطابعات».', 'err');
              });
            return;
          }
          say('جارٍ سحب الصفحات من الاسكانر…', 'busy');
          var dev = devs[0] && devs[0].id;
          if (!dev) throw new Error('قائمة الاسكانرات وصلت بلا معرّف جهاز');
          return fetch(SCAN + '/scan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ device: dev, source: 'flatbed', format: 'images' }) });
        })
        /* أي فرع فوق بينتهي بلا طلب مسح يرجع null، والسلسلة كانت تكمل وتقرأ
           r.ok من undefined فترمي TypeError وتستبدل الرسالة الصحيحة بسطر أحمر. */
        .then(function (r) {
          if (!r) return null;
          if (!r.ok) throw new Error('المسح رفض الطلب (' + r.status + ')');
          var ct = (r.headers.get('Content-Type') || '');
          if (ct.indexOf('application/json') === 0) return r.json();
          return r.blob().then(function (bl) { return { blob: bl }; });
        })
        .then(function (res) {
          down = true; scan.disabled = false;
          if (!res) return;
          var added = [];
          if (res.pages && res.pages.length) {          /* صور منفصلة: كل صفحة ملف */
            res.pages.forEach(function (pg) {
              var bin = atob(pg.b64), arr = new Uint8Array(bin.length);
              for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
              added.push(new File([arr], pg.name, { type: pg.mime || 'image/jpeg' }));
            });
          } else if (res.blob) {                        /* ملف واحد (صفحة واحدة) */
            var t = (res.blob.type || '').toLowerCase();
            var ext = t === 'application/pdf' ? '.pdf' : (t === 'image/png' ? '.png' : (t === 'image/jpeg' ? '.jpg' : '.png'));
            added.push(new File([res.blob], 'scan_' + Date.now() + ext, { type: res.blob.type || 'image/jpeg' }));
          }
          if (!added.length) throw new Error('scan-empty');
          setFiles(files().concat(added));
          say('تم سحب ' + added.length + (added.length === 1 ? ' صفحة' : ' صفحات') + '، وهي محفوظة كمرفق معلّق حتى تضغط حفظ.', 'ok');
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
    wrap.className = 'pf-wrap pf-full'; wrap.setAttribute('data-pf', '');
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
    if (lab) { [].forEach.call(lab.querySelectorAll('small'), function (x) { x.hidden = true; }); }
    if (lab && !lab.querySelector('input,select,textarea')) { lab.style.display = 'none'; }
    host.parentNode.insertBefore(wrap, host.nextSibling);
    init(wrap);
  }

  function initAll() {
    [].forEach.call(document.querySelectorAll('input[type=file][data-pf-auto]'), upgrade);
    [].forEach.call(document.querySelectorAll('.pf-wrap[data-pf]'), init);
  }

  /* طباعة المرفق المعروض في نافذة المعاينة */
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('#pv-print');
    if (!btn) return;
    e.preventDefault();
    var body = document.getElementById('pv-body');
    if (!body) return;
    var im = body.querySelector('img'), fr = body.querySelector('iframe'), cv = body.querySelector('canvas');
    if (!im && cv) {
      /* معاينة PDF مرسومة على canvas: نطبع الصورة المرسومة */
      var w0 = window.open('', '_blank');
      if (!w0) return;
      w0.document.write('<!DOCTYPE html><html dir="rtl"><head><meta charset="utf-8"><style>@page{margin:10mm}html,body{margin:0}img{max-width:100%;max-height:100vh;display:block;margin:0 auto}</style></head><body><img src="' + cv.toDataURL('image/png') + '" onload="window.focus();window.print();window.close();"></body></html>');
      w0.document.close();
      return;
    }
    if (im) {
      var w = window.open('', '_blank');
      if (!w) return;
      w.document.write('<!DOCTYPE html><html dir="rtl"><head><meta charset="utf-8"><style>@page{margin:10mm}html,body{margin:0}img{max-width:100%;max-height:100vh;display:block;margin:0 auto}</style></head><body><img src="' + im.src + '" onload="window.focus();window.print();window.close();"></body></html>');
      w.document.close();
    } else if (fr) {
      try { fr.contentWindow.focus(); fr.contentWindow.print(); } catch (err) {}
    }
  });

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

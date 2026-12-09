/* معاينة مصغّرة للملفات المختارة قبل الرفع (lite): صورة فعلية للصور، وأيقونة بنوع الملف لغيرها */
(function () {
  var CFG = window.LITE_PDFJS || {}, libP = null;
  function loadPdf() {
    if (libP) return libP;
    libP = new Promise(function (ok, no) {
      if (window.pdfjsLib) return ok(window.pdfjsLib);
      var sc = document.createElement('script'); sc.src = CFG.lib;
      sc.onload = function () { window.pdfjsLib.GlobalWorkerOptions.workerSrc = CFG.worker; ok(window.pdfjsLib); };
      sc.onerror = no; document.head.appendChild(sc);
    });
    return libP;
  }
  /* أول صفحة من PDF كصورة مصغّرة (في المتصفح فقط، بدون أي أداة على الخادم). عند الفشل تبقى أيقونة PDF. */
  /* أول صفحة من PDF كصورة داخل العنصر el (يُستبدل بالـcanvas). يُرجع وعداً بالـcanvas، ويفشل بأمان إن لم تتوفر المكتبة. */
  function pdfInto(src, el, maxH) {
    if (!CFG.lib) return Promise.reject(new Error('no-pdfjs'));
    return loadPdf().then(function (lib) { return lib.getDocument(src).promise; }).then(function (doc) { return doc.getPage(1); }).then(function (pg) {
      var v0 = pg.getViewport({ scale: 1 }), h = maxH || (el.classList.contains('th-lg') ? 380 : 260), sc = h / v0.height;
      var vp = pg.getViewport({ scale: sc }), cv = document.createElement('canvas');
      cv.width = Math.max(1, Math.round(vp.width)); cv.height = Math.max(1, Math.round(vp.height));
      cv.className = 'th th-pg' + (h >= 380 ? ' th-lg' : '');
      return pg.render({ canvasContext: cv.getContext('2d'), viewport: vp }).promise.then(function () {
        if (el.parentNode) el.parentNode.replaceChild(cv, el);
        return cv;
      });
    });
  }
  window.litePdfInto = pdfInto;
  function pdfFirstPage(src, el) {
    if (!CFG.lib || el.dataset.pdfDone) return; el.dataset.pdfDone = '1';
    pdfInto(src, el, el.classList.contains('th-lg') ? 380 : 260).catch(function () { /* تبقى الأيقونة */ });
  }
  window.liteScanPdfThumbs = function (root) {
    (root || document).querySelectorAll('[data-pdf]').forEach(function (e) { pdfFirstPage({ url: e.dataset.pdf, withCredentials: true }, e); });
  };
  var IMG = /\.(jpe?g|png|gif|webp|bmp)$/i;
  function ext(n) { var m = /\.([^.]+)$/.exec(n || ''); return (m ? m[1] : 'file').slice(0, 4).toUpperCase(); }
  function kind(n) {
    var e = ext(n).toLowerCase();
    return { pdf: 'pdf', doc: 'word', docx: 'word', xls: 'excel', xlsx: 'excel', csv: 'excel', ppt: 'ppt', pptx: 'ppt', txt: 'txt', zip: 'zip', rar: 'zip' }[e] || 'file';
  }
  function iconFor(f) {
    var th = document.createElement('span'); th.className = 'th th-lg th-k th-' + kind(f.name); th.textContent = ext(f.name); return th;
  }
  function swap(a, b) { if (a.parentNode) a.parentNode.replaceChild(b, a); }
  /* الصور: تُقرأ البايتات أولا ثم تُنشأ صورة من Blob، فلا تظهر أيقونة الصورة المكسورة. أي فشل (قراءة أو فك ترميز) يعود لأيقونة النوع. */
  function imageThumb(f, it) {
    var holder = iconFor(f); holder.textContent = '...'; it.appendChild(holder);
    var rd = new FileReader();
    rd.onerror = function () { swap(holder, iconFor(f)); };
    rd.onload = function () {
      var url = URL.createObjectURL(new Blob([rd.result], { type: f.type || 'image/*' })), img = new Image();
      img.className = 'th th-lg'; img.alt = f.name; img.dataset.u = url;
      img.onload = function () { if (img.naturalWidth > 0) swap(holder, img); else { URL.revokeObjectURL(url); swap(holder, iconFor(f)); } };
      img.onerror = function () { URL.revokeObjectURL(url); swap(holder, iconFor(f)); };
      img.src = url;
    };
    rd.readAsArrayBuffer(f);
  }
  function render(inp, box) {
    box.querySelectorAll('img[data-u]').forEach(function (i) { URL.revokeObjectURL(i.dataset.u); });
    box.innerHTML = '';
    [].forEach.call(inp.files, function (f) {
      var it = document.createElement('div'); it.className = 'th-item'; it.title = f.name; box.appendChild(it);
      if (IMG.test(f.name) || (f.type || '').indexOf('image/') === 0) { imageThumb(f, it); return; }
      var th = iconFor(f); it.appendChild(th);
      if (/\.pdf$/i.test(f.name) || f.type === 'application/pdf') {
        var rd = new FileReader(); rd.onload = function () { pdfFirstPage({ data: new Uint8Array(rd.result) }, th); }; rd.readAsArrayBuffer(f);
      }
    });
    addX(inp, box);
  }
  /* زر × لإزالة ملف مختار قبل الحفظ (اختياري: data-thumbs-x). يعاد بناء قائمة ملفات الحقل بدون الملف المحذوف. */
  function addX(inp, box) {
    if (!inp.hasAttribute('data-thumbs-x')) return;
    [].forEach.call(box.querySelectorAll('.th-item'), function (it, idx) {
      if (it.querySelector('.th-x')) return;
      it.style.position = 'relative';
      var x = document.createElement('button'); x.type = 'button'; x.className = 'th-x'; x.textContent = '\u00d7';
      x.title = 'إزالة الملف'; x.setAttribute('aria-label', 'إزالة الملف');
      x.style.cssText = 'position:absolute;top:6px;left:6px;width:26px;height:26px;border-radius:50%;border:0;background:#c0392b;color:#fff;font-size:18px;line-height:24px;cursor:pointer;padding:0;z-index:2';
      x.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        var dt = new DataTransfer();
        [].forEach.call(inp.files, function (f, i) { if (i !== idx) dt.items.add(f); });
        inp.files = dt.files; inp.dispatchEvent(new Event('change', { bubbles: true }));
      });
      it.appendChild(x);
    });
  }
  document.querySelectorAll('input[type=file][data-lite-thumbs]').forEach(function (inp) {
    var box = document.createElement('div'); box.className = 'th-list';
    var lab = inp.parentNode;
    /* نفس بنية حقل الملف في النظام (ox_select.js): زر بنص رمادي وأيقونة رفع، ويُبنى هنا أيضا لنوافذ lite التي لا يشملها */
    var t = null;
    if (!inp.dataset.oxf) {
      inp.dataset.oxf = '1';
      var b = document.createElement('button'); b.type = 'button'; b.className = 'oxs-btn oxf-btn oxs-empty';
      b.innerHTML = '<span class="oxs-t">ارفع ملفك</span><span class="oxs-ar oxf-ic">⬆</span>';
      inp.classList.add('oxs-native'); inp.tabIndex = -1;
      var w = document.createElement('span'); w.className = 'oxs';
      lab.insertBefore(w, inp); w.appendChild(inp); w.appendChild(b);
      b.addEventListener('click', function (e) { e.stopPropagation(); inp.click(); });
      t = b.querySelector('.oxs-t');
      var upd = function () { var n = inp.files ? inp.files.length : 0; t.textContent = n === 0 ? 'ارفع ملفك' : (n === 1 ? inp.files[0].name : n + ' ملفات'); b.classList.toggle('oxs-empty', n === 0); };
      inp.addEventListener('change', upd); inp.addEventListener('input', upd);
    }
    lab.classList.add('up-field');
    lab.appendChild(box);
    var tries = 0;
    function run() { if (!inp.files || !inp.files.length) { if (inp.value && tries++ < 10) setTimeout(run, 150); else render(inp, box); return; } tries = 0; render(inp, box); }
    inp.addEventListener('change', run); inp.addEventListener('input', run);
    if (inp.form) inp.form.addEventListener('reset', function () { setTimeout(run, 0); });
    run();
  });
})();
if (window.liteScanPdfThumbs) window.liteScanPdfThumbs();

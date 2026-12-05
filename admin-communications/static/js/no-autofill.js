/* إيقاف قائمة الإكمال التلقائي الخاصة بالمتصفح فوق مربعات البحث (Chrome/Safari)
   المتصفحات تتجاهل autocomplete="off" غالباً، لذلك نستخدم new-password + تعطيل التصحيح والاقتراحات. */
(function () {
  var SEL = 'input[name="q"],input[type="search"],input.cmdk-in,input[data-filter],input[data-subject-search],input[data-decision-search],input[data-committee-search]';
  function fix(el) {
    if (!el || el.dataset.oxNoAutofill) return;
    el.dataset.oxNoAutofill = '1';
    el.setAttribute('autocomplete', 'new-password');
    el.setAttribute('autocorrect', 'off');
    el.setAttribute('autocapitalize', 'off');
    el.setAttribute('spellcheck', 'false');
    el.setAttribute('aria-autocomplete', el.getAttribute('aria-autocomplete') || 'list');
    var f = el.form;
    if (f && !f.dataset.oxNoAutofill) { f.dataset.oxNoAutofill = '1'; f.setAttribute('autocomplete', 'off'); }
  }
  function all(root) { [].forEach.call((root || document).querySelectorAll(SEL), fix); }
  all();
  document.addEventListener('DOMContentLoaded', function () { all(); });
  /* مربعات تُبنى لاحقاً (بحث الجداول، نوافذ) */
  var mo = new MutationObserver(function (muts) {
    muts.forEach(function (m) { [].forEach.call(m.addedNodes || [], function (n) { if (n.nodeType === 1) { if (n.matches && n.matches(SEL)) fix(n); all(n); } }); });
  });
  mo.observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener('focusin', function (e) { if (e.target && e.target.matches && e.target.matches(SEL)) fix(e.target); }, true);
})();

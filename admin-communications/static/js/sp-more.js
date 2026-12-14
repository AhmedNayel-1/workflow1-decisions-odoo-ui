/* قوائم «أدوات أخرى» في صفحة الموضوع (details.sp-more في المتابعة والسجل، وdetails.o_more في
   الاتصالات): تفتح بالضغط على الزر، وتقفل بالضغط عليه تاني (سلوك details الأصلي)، وبالضغط في أي
   مكان برّه، وبزرار Esc، وباختيار أي بند جواها.
   مش بنمنع الحدث ولا بنحط غطاء، فالضغط على أي صف أو زر تحت القائمة بيشتغل عادي بعد ما تقفل. */
(function () {
  var MENU = 'details.sp-more, details.o_more';
  var POP = '.sp-more-pop, .o_more_pop';
  function menus() { return [].slice.call(document.querySelectorAll(MENU)); }
  function closeOthers(keep) {
    menus().forEach(function (d) { if (d !== keep && d.open) d.open = false; });
  }
  function closeAll() { menus().forEach(function (d) { if (d.open) d.open = false; }); }

  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var menu = t.closest(MENU);
    if (!menu) { closeAll(); return; }
    if (!t.closest(POP)) { closeOthers(menu); return; }   /* زر الفتح/القفل نفسه */
    /* جوه القائمة: بنقفل عند اختيار بند، وبنسبها مفتوحة لو الضغط على حقل إدخال أو نص */
    if (t.closest('a, button, [role="menuitem"]')) menu.open = false;
  }, true);

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') closeAll();
  });

  /* لو اتبعت نموذج من جوه القائمة، القائمة تقفل قبل الانتقال */
  document.addEventListener('submit', function (e) {
    var t = e.target;
    if (t && t.closest && t.closest(MENU)) closeAll();
  }, true);
})();

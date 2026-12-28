'use strict';

(function () {
  const params = new URLSearchParams(window.location.search);
  const page = document.body.dataset.page;
  const api = window.desktopAPI;

  function $(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = value || '';
  }

  function showStatus(node, kind, text) {
    if (!node) return;
    node.className = 'status ' + kind;
    node.textContent = text;
  }

  if (page === 'loading') {
    setText('address', params.get('address'));
    const change = $('change');
    if (change) change.addEventListener('click', function () { api.openSettings(); });
  }

  if (page === 'error') {
    setText('title', params.get('title'));
    setText('message', params.get('message'));
    setText('address', params.get('address'));
    setText('hint', params.get('hint'));
    const hint = $('hint');
    if (hint && !params.get('hint')) hint.classList.add('hidden');

    const code = params.get('code') || '';
    const retry = $('retry');
    const change = $('change');

    if (code === 'NO_CONFIG') {
      if (retry) retry.classList.add('hidden');
      if (change) {
        change.textContent = 'ضبط العنوان';
        change.classList.add('primary');
        change.classList.remove('link-btn');
      }
    }
    if (retry) retry.addEventListener('click', function () { api.retry(); });
    if (change) change.addEventListener('click', function () { api.openSettings(); });
    const browser = $('browser');
    if (browser) browser.addEventListener('click', function () { api.openInBrowser(); });
  }

  if (page === 'settings') {
    const input = $('url');
    const status = $('status');
    const firstRun = params.get('firstRun') === '1';
    input.value = params.get('url') || '';
    input.focus();
    input.select();

    const cancel = $('cancel');
    if (firstRun && cancel) cancel.classList.add('hidden');

    const test = $('test');
    test.addEventListener('click', function () {
      const value = input.value.trim();
      if (!value) {
        showStatus(status, 'err', 'اكتب عنوان السيرفر أولًا.');
        return;
      }
      showStatus(status, 'pending', 'جارٍ اختبار الاتصال…');
      test.disabled = true;
      api.testConnection(value).then(function (result) {
        test.disabled = false;
        if (result && result.ok) {
          showStatus(status, 'ok', result.message || 'السيرفر موجود ويرد.');
        } else {
          showStatus(status, 'err', (result && result.message) || 'تعذّر الاتصال بالسيرفر.');
        }
      });
    });

    const save = $('save');
    save.addEventListener('click', function () {
      const value = input.value.trim();
      if (!value) {
        showStatus(status, 'err', 'اكتب عنوان السيرفر أولًا.');
        return;
      }
      save.disabled = true;
      api.saveSettings(value).then(function (result) {
        save.disabled = false;
        if (result && result.ok) return;
        showStatus(status, 'err', (result && result.error) || 'تعذّر حفظ العنوان.');
      });
    });

    input.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') {
        event.preventDefault();
        save.click();
      }
    });

    if (cancel) cancel.addEventListener('click', function () { api.cancelSettings(); });
  }
})();

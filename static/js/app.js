/* SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 門王 (monou.jp) */
/* 共通：テーマ切替・確認ダイアログ・メニュー */
(function () {
  'use strict';
  var root = document.documentElement;
  try { var saved = localStorage.getItem('shiftnote-theme'); if (saved) root.setAttribute('data-theme', saved); } catch (e) { /* 保存できない環境 */ }

  document.addEventListener('click', function (ev) {
    var t = ev.target.closest('[data-theme-toggle]');
    if (t) {
      var dark = root.getAttribute('data-theme') === 'dark' ||
        (!root.getAttribute('data-theme') && window.matchMedia('(prefers-color-scheme: dark)').matches);
      var next = dark ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('shiftnote-theme', next); } catch (e) { /* noop */ }
    }
    document.querySelectorAll('details.user-menu[open]').forEach(function (d) { if (!d.contains(ev.target)) d.removeAttribute('open'); });
  });

  document.addEventListener('submit', function (ev) {
    var f = ev.target;
    var msg = f.getAttribute('data-confirm') || (ev.submitter && ev.submitter.getAttribute('data-confirm'));
    if (msg && !window.confirm(msg)) ev.preventDefault();
  });

  document.querySelectorAll('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () {
      var text = b.getAttribute('data-copy');
      var done = function () { var o = b.textContent; b.textContent = 'コピーしました'; setTimeout(function () { b.textContent = o; }, 1500); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done);
      else { var ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); done(); } catch (e) { /* noop */ } ta.remove(); }
    });
  });
})();

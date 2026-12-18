/* SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 門王 (monou.jp) */
/* シフト希望：ぬりえ式カレンダー */
(function () {
  'use strict';
  var R = window.REQ || {};
  var state = R.mine || {};
  var types = R.types || {};
  var cal = document.getElementById('cal');
  if (!cal) return;
  var brush = 'off';
  var timeFrom = '09:00', timeTo = '15:00';
  var dirty = false;

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function markHtml(v) {
    if (!v) return '';
    if (v.k === 'off') return '<span class="stamp' + (v.s ? ' strong' : '') + '">休</span>';
    if (v.k === 'avail') {
      var h = '<span class="ok-mark">出</span>';
      if (v.f && v.to) h += '<span class="tm">' + esc(v.f) + '<br>〜' + esc(v.to) + '</span>';
      return h;
    }
    if (v.k === 'shift' && types[v.t]) {
      var t = types[v.t];
      return '<span class="chip" style="--c:' + t.color + ';--fg:' + t.fg + '">' + esc(t.code) + '</span>';
    }
    return '';
  }

  function render(date, animate) {
    var el = cal.querySelector('[data-date="' + date + '"]');
    if (!el) return;
    var v = state[date];
    el.querySelector('.mk').innerHTML = markHtml(v);
    var nt = el.querySelector('.nt');
    if (v && v.n) { if (!nt) { nt = document.createElement('span'); nt.className = 'nt'; el.appendChild(nt); } nt.title = v.n; }
    else if (nt) nt.remove();
    var label = el.getAttribute('aria-label').split('：')[0];
    el.setAttribute('aria-label', label + (v ? '：' + describe(v) : ''));
    if (animate) { el.classList.remove('flash-in'); void el.offsetWidth; el.classList.add('flash-in'); }
  }

  function describe(v) {
    if (v.k === 'off') return v.s ? '必ず休み' : '休み希望';
    if (v.k === 'avail') return '出勤できる' + (v.f ? ' ' + v.f + '〜' + v.to : '');
    if (v.k === 'shift' && types[v.t]) return types[v.t].name + 'を希望';
    return '';
  }

  function entryFor(b) {
    if (b === 'off') return { k: 'off', s: false };
    if (b === 'off!') return { k: 'off', s: true };
    if (b === 'avail') return { k: 'avail' };
    if (b === 'time') return { k: 'avail', f: timeFrom, to: timeTo };
    if (b.charAt(0) === 't') return { k: 'shift', t: parseInt(b.slice(1), 10) };
    return null;
  }

  function same(a, b) {
    if (!a || !b) return false;
    return a.k === b.k && (a.t || null) === (b.t || null) && !!a.s === !!b.s && (a.f || '') === (b.f || '') && (a.to || '') === (b.to || '');
  }

  function apply(date, mode) {
    // mode: 'toggle' | 'set' | 'clear'
    var cur = state[date];
    if (brush === 'erase' || mode === 'clear') { delete state[date]; render(date, false); return 'clear'; }
    var e = entryFor(brush);
    if (!e) return null;
    if (mode === 'toggle' && same(cur, e)) { delete state[date]; render(date, false); return 'clear'; }
    if (cur && cur.n) e.n = cur.n;
    state[date] = e;
    render(date, true);
    return 'set';
  }

  function changed() { dirty = true; tally(); }

  function tally() {
    var off = 0, strong = 0, av = 0, sh = 0;
    Object.keys(state).forEach(function (d) {
      var v = state[d];
      if (v.k === 'off') { off++; if (v.s) strong++; }
      else if (v.k === 'avail') av++;
      else if (v.k === 'shift') sh++;
    });
    var el = document.getElementById('tally');
    if (!el) return;
    var over = R.maxOff && off > R.maxOff;
    el.innerHTML = '<span class="' + (over ? 'over' : '') + '">休み希望 <b>' + off + '</b>' + (R.maxOff ? ' / ' + R.maxOff + '日' : '日') +
      (strong ? '（うち必ず ' + strong + '）' : '') + '</span><span>出勤できる <b>' + av + '</b>日</span>' +
      (sh ? '<span>勤務の希望 <b>' + sh + '</b>日</span>' : '') +
      (over ? '<span class="over">休み希望が上限を超えています</span>' : '');
    document.querySelectorAll('#req-form button[value=submit]').forEach(function (b) { b.disabled = !!over; });
  }

  // ---- 日付の詳細ダイアログ
  var dlg = document.getElementById('day-dlg');
  var dlgDate = null;
  function openDetail(date) {
    if (!dlg || !dlg.showModal) { var n = prompt('メモ', (state[date] || {}).n || ''); if (n !== null) { state[date] = state[date] || { k: 'avail' }; state[date].n = n; render(date); changed(); } return; }
    dlgDate = date;
    var v = state[date] || {};
    var d = new Date(date + 'T00:00:00');
    document.getElementById('dlg-title').textContent = (d.getMonth() + 1) + '月' + d.getDate() + '日（' + '日月火水木金土'.charAt(d.getDay()) + '）';
    var key = !v.k ? '' : v.k === 'off' ? (v.s ? 'off!' : 'off') : v.k === 'avail' ? 'avail' : 't' + v.t;
    dlg.querySelectorAll('input[name=k]').forEach(function (r) { r.checked = r.value === key; });
    document.getElementById('tf').value = v.f || '';
    document.getElementById('tt').value = v.to || '';
    document.getElementById('dn').value = v.n || '';
    dlg.showModal();
  }
  if (dlg) dlg.addEventListener('close', function () {
    if (dlg.returnValue !== 'ok' || !dlgDate) return;
    var sel = dlg.querySelector('input[name=k]:checked');
    var k = sel ? sel.value : '';
    var note = document.getElementById('dn').value.trim();
    if (!k) { if (note) { state[dlgDate] = { k: 'avail', n: note }; } else delete state[dlgDate]; }
    else {
      var e = entryFor(k === 'avail' ? 'avail' : k);
      if (k === 'avail') { var f = document.getElementById('tf').value, t = document.getElementById('tt').value; if (f && t) { e.f = f; e.to = t; } }
      if (note) e.n = note;
      state[dlgDate] = e;
    }
    render(dlgDate, true); changed();
  });

  var tdlg = document.getElementById('time-dlg');
  if (tdlg) tdlg.addEventListener('close', function () {
    if (tdlg.returnValue === 'ok') {
      timeFrom = document.getElementById('btf').value || timeFrom;
      timeTo = document.getElementById('btt').value || timeTo;
      var b = document.querySelector('[data-brush=time]');
      if (b) b.lastChild.textContent = timeFrom + '〜' + timeTo;
    }
  });

  // ---- ペン選択
  document.querySelectorAll('.brush').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelectorAll('.brush').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
      b.setAttribute('aria-pressed', 'true');
      brush = b.getAttribute('data-brush');
      if (brush === 'time' && tdlg && tdlg.showModal) tdlg.showModal();
    });
  });

  // ---- 日付タップ・ドラッグ塗り（マウス）
  var dragMode = null;
  cal.addEventListener('click', function (ev) {
    var el = ev.target.closest('button.cal-d');
    if (!el || !R.accepting) return;
    if (el._dragged) { el._dragged = false; return; }
    if (brush === 'memo') { openDetail(el.dataset.date); return; }
    apply(el.dataset.date, 'toggle'); changed();
  });
  cal.addEventListener('pointerdown', function (ev) {
    if (ev.pointerType !== 'mouse' || brush === 'memo' || !R.accepting) return;
    var el = ev.target.closest('button.cal-d');
    if (!el) return;
    dragMode = null;
    cal._start = el;
  });
  cal.addEventListener('pointerover', function (ev) {
    if (!cal._start || ev.buttons !== 1) return;
    var el = ev.target.closest('button.cal-d');
    if (!el) return;
    if (!dragMode) {
      dragMode = apply(cal._start.dataset.date, 'toggle') === 'clear' ? 'clear' : 'set';
      cal._start._dragged = true;
    }
    if (el !== cal._start) { apply(el.dataset.date, dragMode); el._dragged = true; }
    changed();
  });
  document.addEventListener('pointerup', function () {
    cal._start = null; dragMode = null;
    setTimeout(function () { cal.querySelectorAll('button.cal-d').forEach(function (b) { b._dragged = false; }); }, 0);
  });

  // ---- 曜日まとめ塗り
  cal.querySelectorAll('button.cal-h').forEach(function (h) {
    h.addEventListener('click', function () {
      if (brush === 'memo') return;
      var wd = h.dataset.wd;
      var days = Array.prototype.slice.call(cal.querySelectorAll('button.cal-d[data-wd="' + wd + '"]'));
      var e = entryFor(brush);
      var allSame = e && days.every(function (d) { return same(state[d.dataset.date], e); });
      days.forEach(function (d) { apply(d.dataset.date, (brush === 'erase' || allSame) ? 'clear' : 'set'); });
      changed();
    });
  });

  // ---- 前回の曜日パターン
  var cp = document.getElementById('copy-prev');
  if (cp) cp.addEventListener('click', function () {
    fetch(R.prevUrl, { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
      var n = 0;
      Object.keys(data).forEach(function (d) { if (!state[d] && cal.querySelector('[data-date="' + d + '"]')) { state[d] = data[d]; render(d, true); n++; } });
      changed();
      cp.textContent = n ? n + '日分を入れました' : '入れられる日はありませんでした';
      cp.disabled = true;
    });
  });

  // ---- 送信
  var form = document.getElementById('req-form');
  form.addEventListener('submit', function () {
    document.getElementById('payload').value = JSON.stringify(state);
    dirty = false;
  });
  ['desired_days', 'comment'].forEach(function (id) {
    var el = document.getElementById(id); if (el) el.addEventListener('input', function () { dirty = true; });
  });
  window.addEventListener('beforeunload', function (e) { if (dirty && R.accepting) { e.preventDefault(); e.returnValue = ''; } });

  Object.keys(state).forEach(function (d) { render(d, false); });
  tally();
})();

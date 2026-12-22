/* SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 門王 (monou.jp) */
/* シフト表エディタ */
(function () {
  'use strict';
  var B = window.BOARD, U = window.BOARD_URLS;
  if (!B) return;
  var WD = '月火水木金土日';
  var table = document.getElementById('board');
  var types = {}, workTypes = [];
  B.types.forEach(function (t) { types[t.id] = t; if (t.kind === 'work') workTypes.push(t); });
  var users = B.users, dates = B.dates;
  var dateIdx = {}; dates.forEach(function (d, i) { dateIdx[d.d] = i; });
  var changes = {};      // "uid|date" -> type id or null
  var needChanges = {};  // "date|tid" -> count
  var undoStack = [];
  var current = workTypes.length ? workTypes[0].id : null;   // 選択中のペン（null=消す）
  var cursor = null;     // {r, c}

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function addDays(ds, n) { var d = new Date(ds + 'T00:00:00'); d.setDate(d.getDate() + n); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }

  // ---------- パレット
  var palette = document.getElementById('palette');
  var palItems = B.types.filter(function (t) { return t.kind !== 'leave'; }).concat(B.types.filter(function (t) { return t.kind === 'leave'; }));
  palette.innerHTML = palItems.map(function (t, i) {
    return '<button type="button" data-t="' + t.id + '" title="' + esc(t.name + ' ' + (t.time || '')) + '"><span class="chip" style="--c:' + t.color + ';--fg:' + t.fg + '">' + esc(t.code) + '</span>' + esc(t.name) + (i < 9 ? ' <kbd>' + (i + 1) + '</kbd>' : '') + '</button>';
  }).join('') + '<button type="button" data-t=""><span class="chip" style="--c:transparent;--fg:inherit;border:1.5px dashed currentColor">×</span>消す <kbd>Del</kbd></button>';
  function setPen(id) {
    current = id;
    palette.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(String(id || '') === b.dataset.t)); });
  }
  palette.addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) setPen(b.dataset.t ? parseInt(b.dataset.t, 10) : null); });
  setPen(current);

  // ---------- 表の描画
  function build() {
    var h = '<thead><tr><th class="name">氏名</th>';
    dates.forEach(function (d) {
      var cls = d.wd === 5 ? 'sat wkend' : (d.wd === 6 || d.hol ? 'sun wkend' : '');
      if (d.hol && d.wd < 5) cls = 'hol wkend';
      h += '<th class="' + cls + '" title="' + esc(d.hol) + '">' + d.day + '</th>';
    });
    h += '<th>出勤</th><th>夜勤</th><th>時間</th><th>連勤</th></tr><tr><th class="name"></th>';
    dates.forEach(function (d) { h += '<th class="' + (d.wd >= 5 || d.hol ? 'wkend' : '') + '">' + WD.charAt(d.wd) + '</th>'; });
    h += '<th></th><th></th><th></th><th></th></tr></thead><tbody>';
    users.forEach(function (u, r) {
      var sub = [];
      if (u.job) sub.push(u.job);
      if (u.emp === 'part') sub.push('パート');
      if (u.desired) sub.push('希望' + u.desired + '日');
      var tip = (u.comment ? '連絡：' + u.comment : '') ;
      h += '<tr data-r="' + r + '"><td class="name" title="' + esc(tip) + '">' + esc(u.name) + (u.comment ? ' ✉' : '') +
        '<span class="sub">' + esc(sub.join('・')) + (u.submitted ? '' : ' <span class="unsub">未提出</span>') + '</span></td>';
      dates.forEach(function (d, c) { h += '<td class="cell' + (d.wd >= 5 || d.hol ? ' wkend' : '') + '" data-r="' + r + '" data-c="' + c + '"><span class="v"></span></td>'; });
      h += '<td class="stat" data-s="days"></td><td class="stat" data-s="nights"></td><td class="stat" data-s="hours"></td><td class="stat" data-s="run"></td></tr>';
    });
    h += '</tbody><tfoot>';
    workTypes.forEach(function (t) {
      h += '<tr data-t="' + t.id + '"><td class="label"><span class="chip" style="--c:' + t.color + ';--fg:' + t.fg + ';font-size:.7rem">' + esc(t.code) + '</span> ' + esc(t.name) + '</td>';
      dates.forEach(function (d, c) { h += '<td class="need" data-c="' + c + '" data-t="' + t.id + '"></td>'; });
      h += '<td colspan="4"></td></tr>';
    });
    h += '</tfoot>';
    table.innerHTML = h;
    users.forEach(function (u, r) { dates.forEach(function (d, c) { paintCell(r, c); }); rowStats(r); });
    dates.forEach(function (d, c) { colStats(c); });
  }

  function cellEl(r, c) { return table.querySelector('td.cell[data-r="' + r + '"][data-c="' + c + '"]'); }

  function paintCell(r, c) {
    var u = users[r], d = dates[c].d, td = cellEl(r, c);
    var v = u.cells[d], rq = u.req[d];
    var cls = 'cell' + ((dates[c].wd >= 5 || dates[c].hol) ? ' wkend' : '');
    var text = '';
    td.removeAttribute('data-rq');
    if (v && types[v.t]) {
      var t = types[v.t];
      cls += ' has' + (t.kind === 'off' ? ' off' : '') + (v.l ? '' : ' auto');
      td.style.setProperty('--c', t.color); td.style.setProperty('--fg', t.fg);
      text = t.code;
    }
    if (rq) {
      cls += ' r-' + rq.k + (rq.s ? ' strong' : '');
      if (rq.k === 'shift' && types[rq.t]) { td.setAttribute('data-rq', types[rq.t].code); if (v && v.t === rq.t) cls += ' r-match'; }
      if (rq.k === 'off' && v && types[v.t] && types[v.t].kind === 'work') cls += ' conflict';
    }
    if (changes[u.id + '|' + d] !== undefined) cls += ' dirty';
    if (cursor && cursor.r === r && cursor.c === c) cls += ' cursor';
    td.className = cls;
    td.firstChild.textContent = text;
  }

  function rowStats(r) {
    var u = users[r], days = 0, nights = 0, mins = 0, run = 0, best = 0;
    // 期間前7日分も連勤計算に含める
    var pre = Object.keys(u.prev).sort();
    pre.forEach(function (d) { var t = types[u.prev[d]]; if (t && t.kind === 'work') { run++; best = Math.max(best, run); } else run = 0; });
    if (pre.length && pre[pre.length - 1] !== addDays(dates[0].d, -1)) run = 0;
    dates.forEach(function (dd) {
      var v = u.cells[dd.d], t = v && types[v.t];
      if (t && t.kind === 'work') { days++; mins += t.min; if (t.night) nights++; run++; best = Math.max(best, run); } else run = 0;
    });
    var row = table.querySelector('tr[data-r="' + r + '"]');
    function set(key, val, bad, tip) { var td = row.querySelector('[data-s="' + key + '"]'); td.textContent = val; td.classList.toggle('bad', !!bad); td.title = tip || ''; }
    set('days', days, (u.min && days < u.min) || (u.max && days > u.max), (u.min ? '最低' + u.min + '日' : '') + (u.max ? ' 最大' + u.max + '日' : ''));
    set('nights', nights || '', u.maxn != null && nights > u.maxn, u.maxn != null ? '上限' + u.maxn + '回' : '');
    set('hours', Math.round(mins / 6) / 10, u.maxh && mins > u.maxh * 60, u.maxh ? '上限' + u.maxh + '時間' : '');
    set('run', best, u.maxc && best > u.maxc, u.maxc ? '上限' + u.maxc + '日' : '');
  }

  function needOf(c, tid) {
    var d = dates[c].d, k = d + '|' + tid;
    if (needChanges[k] !== undefined) return needChanges[k];
    return (B.needs[d] || {})[tid] || 0;
  }

  function colStats(c) {
    var d = dates[c].d;
    workTypes.forEach(function (t) {
      var n = 0;
      users.forEach(function (u) { var v = u.cells[d]; if (v && v.t === t.id) n++; });
      var need = needOf(c, t.id);
      var td = table.querySelector('td.need[data-c="' + c + '"][data-t="' + t.id + '"]');
      td.textContent = need || n ? n + '/' + need : '';
      td.className = 'need' + (n < need ? ' short' : n > need ? ' over' : need ? ' ok' : '');
      td.title = dates[c].d + ' ' + t.name + '：' + n + '人（必要 ' + need + '人）';
    });
  }

  // ---------- 編集
  function setCell(r, c, tid, batch) {
    var u = users[r], d = dates[c].d;
    var before = u.cells[d] ? u.cells[d].t : null;
    if (before === tid) return;
    batch.push({ r: r, c: c, before: before, beforeObj: u.cells[d] ? JSON.parse(JSON.stringify(u.cells[d])) : null });
    if (tid == null) delete u.cells[d]; else u.cells[d] = { t: tid, l: true, n: '' };
    changes[u.id + '|' + d] = tid;
    paintCell(r, c);
  }

  function paint(r, c, batch) {
    var tid = current;
    var u = users[r], d = dates[c].d;
    var prev = u.cells[d] ? u.cells[d].t : null;
    // 夜勤→明け のセットを消すときは翌日の明けも消す
    if (prev && types[prev] && types[prev].next && (tid == null || tid !== prev) && c + 1 < dates.length) {
      var nv = u.cells[dates[c + 1].d];
      if (nv && nv.t === types[prev].next) setCell(r, c + 1, null, batch);
    }
    setCell(r, c, tid, batch);
    if (tid && types[tid].next && c + 1 < dates.length) {
      var nx = u.cells[dates[c + 1].d];
      if (!nx || types[nx.t].kind === 'off') setCell(r, c + 1, types[tid].next, batch);
    }
  }

  function commit(batch) {
    if (!batch.length) return;
    undoStack.push(batch);
    var rows = {}, cols = {};
    batch.forEach(function (b) { rows[b.r] = 1; cols[b.c] = 1; });
    Object.keys(rows).forEach(function (r) { rowStats(+r); });
    Object.keys(cols).forEach(function (c) { colStats(+c); });
    markDirty();
  }

  function undo() {
    var batch = undoStack.pop();
    if (!batch) return;
    for (var i = batch.length - 1; i >= 0; i--) {
      var b = batch[i], u = users[b.r], d = dates[b.c].d;
      if (b.beforeObj) u.cells[d] = b.beforeObj; else delete u.cells[d];
      changes[u.id + '|' + d] = b.before;
      paintCell(b.r, b.c);
    }
    var rows = {}, cols = {};
    batch.forEach(function (b) { rows[b.r] = 1; cols[b.c] = 1; });
    Object.keys(rows).forEach(function (r) { rowStats(+r); });
    Object.keys(cols).forEach(function (c) { colStats(+c); });
    markDirty();
  }

  var saveBtn = document.getElementById('save'), undoBtn = document.getElementById('undo'), stateEl = document.getElementById('save-state');
  function pending() { return Object.keys(changes).length + Object.keys(needChanges).length; }
  function markDirty() {
    var n = pending();
    saveBtn.disabled = n === 0;
    undoBtn.disabled = undoStack.length === 0;
    stateEl.textContent = n ? '未保存の変更 ' + n + ' 件' : '保存済み';
    stateEl.classList.toggle('dirty', n > 0);
  }

  // マウス：押したままなぞると連続で入る / タッチ：タップ
  var dragging = null;
  table.addEventListener('pointerdown', function (e) {
    var td = e.target.closest('td.cell');
    if (td) {
      e.preventDefault();
      var r = +td.dataset.r, c = +td.dataset.c;
      moveCursor(r, c);
      dragging = [];
      paint(r, c, dragging);
      if (e.pointerType !== 'mouse') { commit(dragging); dragging = null; }
      return;
    }
    var nd = e.target.closest('td.need');
    if (nd) editNeed(+nd.dataset.c, +nd.dataset.t);
  });
  table.addEventListener('pointerover', function (e) {
    if (!dragging || e.buttons !== 1) return;
    var td = e.target.closest('td.cell');
    if (td) paint(+td.dataset.r, +td.dataset.c, dragging);
  });
  document.addEventListener('pointerup', function () { if (dragging) { commit(dragging); dragging = null; } });

  function editNeed(c, tid) {
    var cur = needOf(c, tid);
    var v = prompt(dates[c].d + ' ' + types[tid].name + ' の必要人数（この日だけ）', cur);
    if (v === null) return;
    v = parseInt(v, 10);
    if (isNaN(v) || v < 0) return;
    needChanges[dates[c].d + '|' + tid] = v;
    colStats(c);
    markDirty();
  }

  // ツールチップ
  var tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; document.body.appendChild(tip);
  table.addEventListener('mousemove', function (e) {
    var td = e.target.closest('td.cell');
    if (!td) { tip.hidden = true; return; }
    var u = users[+td.dataset.r], d = dates[+td.dataset.c], v = u.cells[d.d], rq = u.req[d.d];
    var lines = [u.name + '　' + d.d.slice(5).replace('-', '/') + '(' + WD.charAt(d.wd) + ')' + (d.hol ? ' ' + d.hol : '')];
    if (v && types[v.t]) lines.push('シフト：' + types[v.t].name + (v.n ? '（' + v.n + '）' : '') + (v.l ? '' : '［自動］'));
    if (rq) {
      var s = rq.k === 'off' ? (rq.s ? '必ず休み' : '休み希望') : rq.k === 'avail' ? '出勤できる' + (rq.f ? ' ' + rq.f + '〜' + rq.to : '') : (types[rq.t] ? types[rq.t].name + 'を希望' : '');
      lines.push('希望：' + s + (rq.n ? '　' + rq.n : ''));
    }
    tip.textContent = lines.join('\n');
    tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, window.innerWidth - 290) + 'px';
    tip.style.top = (e.clientY + 16) + 'px';
  });
  table.addEventListener('mouseleave', function () { tip.hidden = true; });

  // キーボード
  function moveCursor(r, c) {
    var old = cursor; cursor = { r: r, c: c };
    if (old) paintCell(old.r, old.c);
    paintCell(r, c);
    var td = cellEl(r, c); if (td && td.scrollIntoView) td.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }
  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key === 'z') { e.preventDefault(); undo(); return; }
    if (!cursor || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
    var r = cursor.r, c = cursor.c;
    if (e.key === 'ArrowRight') c = Math.min(dates.length - 1, c + 1);
    else if (e.key === 'ArrowLeft') c = Math.max(0, c - 1);
    else if (e.key === 'ArrowDown') r = Math.min(users.length - 1, r + 1);
    else if (e.key === 'ArrowUp') r = Math.max(0, r - 1);
    else if (/^[1-9]$/.test(e.key) && palItems[+e.key - 1]) {
      setPen(palItems[+e.key - 1].id); var b = []; paint(r, c, b); commit(b); c = Math.min(dates.length - 1, c + 1);
    } else if (e.key === 'Delete' || e.key === 'Backspace' || e.key === '0') {
      var keep = current; setPen(null); var b2 = []; paint(r, c, b2); commit(b2); setPen(keep); c = Math.min(dates.length - 1, c + 1);
    } else return;
    e.preventDefault();
    moveCursor(r, c);
  });

  // ---------- 保存
  function save() {
    if (!pending()) return Promise.resolve();
    var body = { changes: [], needs: [], notify: !!(document.getElementById('notify') || {}).checked };
    Object.keys(changes).forEach(function (k) { var p = k.split('|'); body.changes.push({ u: +p[0], d: p[1], t: changes[k] }); });
    Object.keys(needChanges).forEach(function (k) { var p = k.split('|'); body.needs.push({ d: p[0], t: +p[1], c: needChanges[k] }); });
    saveBtn.disabled = true;
    stateEl.textContent = '保存しています…';
    return fetch(U.save, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': window.SHIFTNOTE.csrf }, body: JSON.stringify(body) })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (res) {
        Object.keys(needChanges).forEach(function (k) { var p = k.split('|'); (B.needs[p[0]] = B.needs[p[0]] || {})[p[1]] = needChanges[k]; });
        changes = {}; needChanges = {}; undoStack = [];
        users.forEach(function (u, r) { dates.forEach(function (d, c) { paintCell(r, c); }); });
        markDirty();
        stateEl.textContent = '保存しました（' + res.saved + 'マス）';
      })
      .catch(function () { saveBtn.disabled = false; stateEl.textContent = '保存できませんでした。通信状態を確認してもう一度押してください。'; stateEl.classList.add('dirty'); });
  }
  saveBtn.addEventListener('click', save);
  undoBtn.addEventListener('click', undo);
  window.addEventListener('beforeunload', function (e) { if (pending()) { e.preventDefault(); e.returnValue = ''; } });

  document.getElementById('show-req').addEventListener('change', function (e) {
    document.getElementById('board-wrap').classList.toggle('show-req', e.target.checked);
  });
  var autoBtn = document.getElementById('open-auto'), autoDlg = document.getElementById('auto-dlg');
  autoBtn.addEventListener('click', function () {
    if (pending() && !confirm('保存していない変更があります。自動作成の前に保存しますか？（キャンセルで中止）')) return;
    save().then(function () { autoDlg.showModal(); });
  });

  // 自動作成後の注意点
  fetch(U.warnings, { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (res) {
    if (res.w && res.w.length) {
      document.getElementById('warn-list').innerHTML = res.w.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('');
      document.getElementById('warn-sum').textContent = '調整が必要な点が ' + res.w.length + ' 件あります';
      document.getElementById('warn-box').hidden = false;
    }
  }).catch(function () {});

  build();
  markDirty();
})();

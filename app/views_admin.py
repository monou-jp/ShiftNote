# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""管理画面：募集期間・希望一覧・シフト作成・職員・マスタ・承認・設定"""
import csv
import datetime
import io
import json
import os
import re
import tempfile

import bottle
from bottle import request, response

from .config import config
from . import models as M
from . import security as sec
from . import services as S
from . import settings as st
from . import scheduler
from .holidays import holiday_name
from .web import (app, render, redirect, form, form_int, form_bool, form_list, query, query_int,
                  parse_date, parse_datetime, current_user, manager_required, admin_required,
                  managed_departments, can_manage_user, flash, notify, audit, absolute_url,
                  valid_time, safe_path, WEEKDAYS)
from .views_auth import valid_email

COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


def _csv_cell(v):
    """CSV を Excel で開いたときに数式として実行されないようにする（CSV インジェクション対策）"""
    if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + v
    return v


def _csv_row(values):
    return [_csv_cell(v) for v in values]


def _periods_for(user):
    q = M.Period.select().order_by(M.Period.start_date.desc(), M.Period.id.desc())
    depts = managed_departments(user)
    if depts is not None:
        q = q.where((M.Period.department.in_(depts)) | (M.Period.department.is_null()))
    return list(q)


def _get_period(pid, write=False):
    """募集期間を取得する。write=True は期間そのものの変更（編集・削除・状態変更）

    全部署向け（部署なし）の募集期間は、責任者も閲覧・自部署分のシフト作成はできますが、
    期間の編集・削除・公開などは管理者だけが行えます。
    """
    p = M.Period.get_or_none(M.Period.id == pid)
    if not p:
        bottle.abort(404, '募集期間が見つかりません。')
    depts = managed_departments(current_user())
    if depts is not None and p.department_id not in depts and p.department_id is not None:
        bottle.abort(403, 'この部署の募集期間は操作できません。')
    if write and depts is not None and p.department_id is None:
        bottle.abort(403, '全部署向けの募集期間は、管理者だけが変更できます。')
    return p


def _period_users(period):
    users = S.period_staff(period)
    depts = managed_departments(current_user())
    if depts is not None:
        users = [u for u in users if u.department_id in depts]
    return users


def _need_department(period):
    """必要人数をどの部署で見るか。全部署向けの期間を責任者が扱う場合は自部署の必要人数を使う"""
    if period.department_id:
        return period.department_id
    depts = managed_departments(current_user())
    if depts is None:
        return None
    return depts[0] if depts else -1


# ------------------------------------------------------------ ダッシュボード
@app.route('/admin')
@manager_required
def admin_home():
    user = current_user()
    periods = [p for p in _periods_for(user) if p.status != 'published' or p.end_date >= datetime.date.today()][:6]
    rows = []
    for p in periods:
        users = _period_users(p)
        ids = [u.id for u in users]
        submitted = M.Submission.select().where((M.Submission.period == p) & (M.Submission.user.in_(ids)) &
                                                (M.Submission.submitted_at.is_null(False))).count() if ids else 0
        rows.append((p, submitted, len(users)))
    depts = managed_departments(user)
    lq = M.LeaveRequest.select().join(M.User, on=(M.LeaveRequest.user == M.User.id)).where(M.LeaveRequest.status == 'pending')
    eq = M.Exchange.select().join(M.User, on=(M.Exchange.requester == M.User.id)).where(M.Exchange.status == 'accepted')
    if depts is not None:
        lq = lq.where(M.User.department.in_(depts))
        eq = eq.where(M.User.department.in_(depts))
    staff_count = M.User.select().where(M.User.active == True).count()  # noqa: E712
    return render('admin/home.html', rows=rows, pending_leaves=lq.count(), pending_exchanges=eq.count(),
                  staff_count=staff_count, has_types=bool(S.shift_types(['work'])))


# ------------------------------------------------------------ 募集期間
@app.route('/admin/periods')
@manager_required
def period_list():
    user = current_user()
    rows = []
    for p in _periods_for(user):
        ids = [u.id for u in _period_users(p)]
        submitted = M.Submission.select().where((M.Submission.period == p) & (M.Submission.user.in_(ids)) &
                                                (M.Submission.submitted_at.is_null(False))).count() if ids else 0
        rows.append((p, submitted, len(ids)))
    return render('admin/periods.html', rows=rows)


def _next_month_defaults():
    today = datetime.date.today()
    first = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    start, end = S.month_bounds(first.year, first.month)
    deadline = datetime.datetime.combine(today.replace(day=min(20, 28)), datetime.time(23, 59))
    if deadline.date() < today:
        deadline = datetime.datetime.combine(today + datetime.timedelta(days=7), datetime.time(23, 59))
    return start, end, deadline


@app.route('/admin/periods/new', method=['GET', 'POST'])
@app.route('/admin/periods/<pid:int>/edit', method=['GET', 'POST'])
@manager_required
def period_edit(pid=None):
    user = current_user()
    period = _get_period(pid, write=True) if pid else None
    error = None
    depts = S.departments()
    allowed_depts = managed_departments(user)
    if allowed_depts is not None:
        depts = [d for d in depts if d.id in allowed_depts]
    if request.method == 'POST':
        sd = parse_date(form('start_date'))
        ed = parse_date(form('end_date'))
        dl = parse_datetime(form('deadline'))
        dept_id = form_int('department')
        if allowed_depts is not None and dept_id not in allowed_depts:
            dept_id = allowed_depts[0] if allowed_depts else None
        if not sd or not ed or ed < sd:
            error = '開始日と終了日を正しく入力してください。'
        elif (ed - sd).days > 62:
            error = '期間は62日以内にしてください。'
        else:
            title = form('title') or ('%d年%d月' % (sd.year, sd.month))
            p = period or M.Period()
            p.title = title[:100]
            p.start_date, p.end_date, p.deadline = sd, ed, dl
            p.department = dept_id
            p.message = form('message')[:2000]
            p.max_off = form_int('max_off', 0) or 0
            if not period:
                p.status = 'open' if form('open_now') else 'draft'
            p.save()
            audit('period_save', '#%d %s' % (p.id, p.title))
            if not period and p.status == 'open':
                _announce_open(p)
            flash('募集期間「%s」を保存しました。' % p.title)
            redirect('/admin/periods/%d' % p.id)
    sd, ed, dl = _next_month_defaults()
    preset = st.get('industry')
    from .presets import PRESETS
    default_max_off = PRESETS.get(preset, {}).get('max_off', 0)
    return render('admin/period_edit.html', period=period, error=error, depts=depts,
                  defaults={'start': sd, 'end': ed, 'deadline': dl, 'max_off': default_max_off})


def _announce_open(p):
    for u in _period_users(p):
        notify(u, '「%s」のシフト希望の受付が始まりました' % p.title, '/requests/%d' % p.id)


@app.route('/admin/periods/<pid:int>/delete', method='POST')
@manager_required
def period_delete(pid):
    p = _get_period(pid, write=True)
    if form('confirm') != p.title:
        flash('確認のため、期間名を正しく入力してください。', 'error')
        redirect('/admin/periods/%d/edit' % pid)
    title = p.title
    p.delete_instance(recursive=True)
    audit('period_delete', title)
    flash('「%s」を削除しました（作成済みのシフトは残っています）。' % title)
    redirect('/admin/periods')


@app.route('/admin/periods/<pid:int>')
@manager_required
def period_detail(pid):
    p = _get_period(pid)
    users = _period_users(p)
    subs = dict((s.user_id, s) for s in M.Submission.select().where(M.Submission.period == p))
    reqs = S.requests_map(p, users)
    rows = []
    for u in users:
        r = reqs.get(u.id, {})
        rows.append({'user': u, 'sub': subs.get(u.id),
                     'off': sum(1 for x in r.values() if x.kind == 'off'),
                     'work': sum(1 for x in r.values() if x.kind != 'off')})
    submitted = sum(1 for r in rows if r['sub'] and r['sub'].submitted_at)
    return render('admin/period_detail.html', p=p, rows=rows, submitted=submitted,
                  link_login=st.flag('login_link'))


@app.route('/admin/periods/<pid:int>/status', method='POST')
@manager_required
def period_status(pid):
    p = _get_period(pid, write=True)
    new = form('status')
    if new not in M.Period.STATUS_LABELS:
        bottle.abort(400)
    old = p.status
    p.status = new
    if new == 'published':
        p.published_at = M.now()
    p.save()
    audit('period_status', '#%d %s → %s' % (p.id, old, new))
    if new == 'open' and old == 'draft':
        _announce_open(p)
    if new == 'published':
        for u in _period_users(p):
            notify(u, '「%s」のシフトが公開されました' % p.title, '/shifts?m=%s' % p.start_date.strftime('%Y-%m'))
        flash('シフトを公開しました。職員に通知しました。')
    else:
        flash('状態を「%s」にしました。' % p.status_label)
    redirect(safe_path(form('back')) or '/admin/periods/%d' % pid)


@app.route('/admin/periods/<pid:int>/remind', method='POST')
@manager_required
def period_remind(pid):
    p = _get_period(pid)
    subs = set(s.user_id for s in M.Submission.select().where(
        (M.Submission.period == p) & (M.Submission.submitted_at.is_null(False))))
    n = 0
    dl = ''
    if p.deadline:
        dl = '（締切 %d/%d %02d:%02d）' % (p.deadline.month, p.deadline.day, p.deadline.hour, p.deadline.minute)
    for u in _period_users(p):
        if u.id not in subs:
            notify(u, '「%s」のシフト希望がまだ提出されていません%s' % (p.title, dl), '/requests/%d' % p.id)
            n += 1
    audit('period_remind', '#%d %d人' % (p.id, n))
    flash('未提出の %d 人にお知らせを送りました。' % n)
    redirect('/admin/periods/%d' % pid)


# ------------------------------------------------------------ シフト表（作成画面）
def _board_payload(p, users):
    dates = p.dates()
    types = S.shift_types()
    reqs = S.requests_map(p, users)
    amap = S.assignments_map(users, dates[0] - datetime.timedelta(days=7), dates[-1])
    needs = S.needs_for(_need_department(p), dates)
    subs = dict((s.user_id, s) for s in M.Submission.select().where(M.Submission.period == p))
    closed = S.closed_days(dates[0], dates[-1])
    data = {
        'period': {'id': p.id, 'title': p.title, 'status': p.status},
        'dates': [{'d': d.isoformat(), 'day': d.day, 'wd': d.weekday(),
                   'hol': holiday_name(d) or closed.get(d) or ''} for d in dates],
        'types': [{'id': t.id, 'code': t.code, 'name': t.name, 'kind': t.kind, 'color': t.color,
                   'fg': t.text_color(), 'night': t.is_night, 'next': t.next_type_id,
                   'min': t.minutes(), 'time': t.time_label} for t in types],
        'users': [], 'needs': {},
    }
    for u in users:
        cells = {}
        prev = {}
        for d, a in amap.get(u.id, {}).items():
            if d < dates[0]:
                prev[d.isoformat()] = a.shift_type_id
            else:
                cells[d.isoformat()] = {'t': a.shift_type_id, 'l': a.locked, 'n': a.note}
        rq = {}
        for d, r in reqs.get(u.id, {}).items():
            rq[d.isoformat()] = {'k': r.kind, 't': r.shift_type_id, 's': r.strong,
                                 'f': r.time_from or '', 'to': r.time_to or '', 'n': r.note}
        sub = subs.get(u.id)
        data['users'].append({
            'id': u.id, 'name': u.name, 'emp': u.employment, 'job': u.job_role.name if u.job_role else '',
            'cells': cells, 'prev': prev, 'req': rq,
            'submitted': bool(sub and sub.submitted_at), 'desired': sub.desired_days if sub else None,
            'comment': sub.comment if sub else '',
            'min': u.min_days, 'max': u.max_days, 'maxc': u.max_consecutive, 'maxn': u.max_nights,
            'maxh': u.max_hours,
        })
    for (d, t), c in needs.items():
        data['needs'].setdefault(d.isoformat(), {})[str(t)] = c
    return data


@app.route('/admin/periods/<pid:int>/board')
@manager_required
def board(pid):
    p = _get_period(pid)
    users = _period_users(p)
    data = _board_payload(p, users)
    return render('admin/board.html', p=p, data=data)


@app.route('/admin/periods/<pid:int>/board/save', method='POST')
@manager_required
def board_save(pid):
    p = _get_period(pid)
    users = dict((u.id, u) for u in _period_users(p))
    types = dict((t.id, t) for t in S.shift_types(active_only=False))
    try:
        body = request.json or {}
    except Exception:
        body = {}
    if not isinstance(body, dict):
        bottle.abort(400, '送信内容が正しくありません。')
    changes = [c for c in (body.get('changes') or []) if isinstance(c, dict)]
    valid = set(d.isoformat() for d in p.dates())
    n = 0
    with M.db.atomic():
        for c in changes:
            uid, ds, tid = c.get('u'), c.get('d'), c.get('t')
            if uid not in users or ds not in valid:
                continue
            d = parse_date(ds)
            if tid in (None, '', 0):
                S.set_assignment(users[uid], d, None)
            elif tid in types:
                S.set_assignment(users[uid], d, types[tid], locked=True, note=str(c.get('n') or '')[:50])
            else:
                continue
            n += 1
        for dn in body.get('needs') or []:
            if not isinstance(dn, dict):
                continue
            ds, tid, cnt = dn.get('d'), dn.get('t'), dn.get('c')
            if ds not in valid or tid not in types:
                continue
            try:
                cnt = None if cnt is None or str(cnt) == '' else min(999, max(0, int(cnt)))
            except (TypeError, ValueError):
                continue
            d = parse_date(ds)
            nd = _need_department(p)
            if nd == -1:
                continue
            q = M.DateNeed.select().where((M.DateNeed.date == d) & (M.DateNeed.shift_type == tid))
            q = q.where(M.DateNeed.department == nd) if nd else q.where(M.DateNeed.department.is_null())
            M.DateNeed.delete().where(M.DateNeed.id.in_([x.id for x in q])).execute()
            if cnt is not None:
                M.DateNeed.create(department=nd, shift_type=tid, date=d, count=cnt)
    if n:
        audit('board_save', '#%d %dセル' % (p.id, n))
        if p.status == 'published' and body.get('notify'):
            touched = set(c.get('u') for c in changes if c.get('u') in users)
            for uid in touched:
                notify(users[uid], '「%s」のシフトが変更されました' % p.title, '/shifts?m=%s' % p.start_date.strftime('%Y-%m'))
    return {'ok': True, 'saved': n}


@app.route('/admin/periods/<pid:int>/auto', method='POST')
@manager_required
def board_auto(pid):
    p = _get_period(pid)
    res = scheduler.generate(p, keep_existing=form_bool('keep'), fill_off=form_bool('fill_off'),
                             users=_period_users(p), need_department=_need_department(p))

    audit('board_auto', '#%d %dセル' % (p.id, res['count']))
    msg = '自動作成で %d マスを埋めました。' % res['count']
    if res['warnings']:
        flash(msg + ' 人が足りない日などがあります。表の下の段（赤）と、上の「調整が必要な点」を確認してください。', 'warn')
        from .web import set_cookie
        set_cookie('kb_w', sec.sign(config.secret_key, {'w': res['warnings'][:60], 'p': p.id}))
    else:
        flash(msg)
    redirect('/admin/periods/%d/board' % pid)


@app.route('/admin/periods/<pid:int>/clear', method='POST')
@manager_required
def board_clear(pid):
    p = _get_period(pid)
    ids = [u.id for u in _period_users(p)]
    q = M.Assignment.delete().where((M.Assignment.user.in_(ids)) & (M.Assignment.date >= p.start_date) &
                                    (M.Assignment.date <= p.end_date))
    if not form_bool('all'):
        q = q.where(M.Assignment.locked == False)  # noqa: E712
    n = q.execute()
    audit('board_clear', '#%d %dセル' % (p.id, n))
    flash('%d マスを消しました。' % n)
    redirect('/admin/periods/%d/board' % pid)


@app.route('/admin/periods/<pid:int>/warnings')
@manager_required
def board_warnings(pid):
    data = sec.unsign(config.secret_key, request.get_cookie('kb_w'))
    from .web import delete_cookie
    delete_cookie('kb_w')
    if not data or data.get('p') != pid:
        return {'w': []}
    return {'w': data.get('w', [])}


def _table(p, users):
    dates = p.dates()
    amap = S.assignments_map(users, dates[0], dates[-1])
    types = S.shift_types()
    rows = []
    for u in users:
        cells = amap.get(u.id, {})
        stats = S.user_stats(u, cells, dates[0], dates[-1])
        rows.append((u, cells, stats))
    totals = {}
    for d in dates:
        for t in types:
            totals[(d, t.id)] = sum(1 for (_u, c, _s) in rows if d in c and c[d].shift_type_id == t.id)
    return dates, types, rows, totals


@app.route('/admin/periods/<pid:int>/print')
@manager_required
def board_print(pid):
    p = _get_period(pid)
    dates, types, rows, totals = _table(p, _period_users(p))
    closed = S.closed_days(dates[0], dates[-1])
    return render('admin/print.html', p=p, dates=dates, types=types, rows=rows, totals=totals, closed=closed,
                  show_requests=query('req') == '1', reqs=S.requests_map(p))


@app.route('/admin/periods/<pid:int>/csv')
@manager_required
def board_csv(pid):
    p = _get_period(pid)
    dates, types, rows, totals = _table(p, _period_users(p))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['職員ID', '氏名', '職種'] + ['%d/%d(%s)' % (d.month, d.day, WEEKDAYS[d.weekday()]) for d in dates]
               + ['出勤日数', '夜勤', '時間'])
    for u, cells, stats in rows:
        w.writerow(_csv_row([u.login_id, u.name, u.job_role.name if u.job_role else '']
                            + [cells[d].shift_type.code if d in cells else '' for d in dates]
                            + [stats['days'], stats['nights'], stats['hours']]))
    for t in types:
        if t.kind == 'work':
            w.writerow(_csv_row(['', '%s 人数' % t.name, ''] + [totals[(d, t.id)] for d in dates]))
    response.content_type = 'text/csv; charset=utf-8'
    fname = 'shift_%s.csv' % p.start_date.strftime('%Y%m%d')
    response.set_header('Content-Disposition', 'attachment; filename="%s"' % fname)
    return '﻿' + buf.getvalue()


# ------------------------------------------------------------ 職員
@app.route('/admin/staff')
@manager_required
def staff_list():
    user = current_user()
    dept = query_int('dept')
    depts = managed_departments(user)
    q = M.User.select().order_by(M.User.active.desc(), M.User.sort, M.User.kana, M.User.id)
    if depts is not None:
        q = q.where(M.User.department.in_(depts))
    if dept:
        q = q.where(M.User.department == dept)
    if not query('all'):
        q = q.where(M.User.active == True)  # noqa: E712
    return render('admin/staff.html', staff=list(q), depts=S.departments(), dept=dept, request_all=query('all'),
                  link_login=st.flag('login_link'))


def _staff_form(u, is_new):
    errors = []
    login_id = form('login_id')
    if not login_id or not form('name'):
        errors.append('職員IDと氏名は必須です。')
    dup = M.User.select().where(M.User.login_id == login_id)
    if not is_new:
        dup = dup.where(M.User.id != u.id)
    if dup.exists():
        errors.append('職員ID「%s」はすでに使われています。' % login_id)
    me = current_user()
    role = form('role') if form('role') in ('admin', 'manager', 'staff') else 'staff'
    if not me.is_admin and role == 'admin':
        role = 'manager'
    if not is_new and u.id == me.id and role != 'admin' and me.is_admin:
        errors.append('自分自身の管理者権限は外せません。')
    if not is_new and u.id == me.id and not form_bool('active'):
        errors.append('自分自身を無効にはできません。')
    email = form('email')
    if email and not valid_email(email):
        errors.append('メールアドレスの形式が正しくありません。')
    job_role = form_int('job_role')
    if job_role and not M.JobRole.select().where(M.JobRole.id == job_role).exists():
        job_role = None
    dept = form_int('department')
    if dept and not M.Department.select().where(M.Department.id == dept).exists():
        dept = None
    if not me.is_admin:
        allowed = managed_departments(me)
        if dept not in allowed:
            dept = allowed[0] if allowed else None
    pw = request.forms.getunicode('password') or ''
    if pw and len(pw) < 8:
        errors.append('パスワードは8文字以上にしてください。')
    if errors:
        return errors
    u.login_id = login_id[:50]
    u.name = form('name')[:50]
    u.kana = form('kana')[:50]
    u.email = email[:200]
    u.department = dept
    u.job_role = job_role
    u.employment = 'part' if form('employment') == 'part' else 'full'
    u.role = role
    for f in ('min_days', 'max_days', 'max_consecutive', 'max_nights', 'max_hours'):
        v = form_int(f)
        setattr(u, f, None if v is None or v < 0 else min(v, 9999))
    u.allowed_types = ','.join(str(int(x)) for x in form_list('allowed_types') if x.isdigit())
    u.sort = form_int('sort', 0) or 0
    u.note = form('note')[:1000]
    if not is_new:
        was_active = u.active
        u.active = form_bool('active')
        if was_active and not u.active:
            u.session_version += 1   # 無効にした職員のログインを解除
    if pw:
        u.password_hash = sec.hash_password(pw)
        u.session_version += 1
    if is_new and not u.login_token:
        u.login_token = sec.new_token()
    u.save()
    return []


@app.route('/admin/staff/new', method=['GET', 'POST'])
@app.route('/admin/staff/<uid:int>', method=['GET', 'POST'])
@manager_required
def staff_edit(uid=None):
    me = current_user()
    u = M.User.get_or_none(M.User.id == uid) if uid else M.User()
    if uid and (not u or not can_manage_user(me, u)):
        bottle.abort(404, '職員が見つかりません。')
    errors = []
    if request.method == 'POST':
        if config.demo and uid and request.forms.getunicode('password'):
            errors = ['デモではパスワードは変更できません。']
        else:
            errors = _staff_form(u, uid is None)
        if not errors:
            audit('staff_save', '%s %s' % (u.login_id, u.name))
            flash('%s さんを保存しました。' % u.name)
            redirect('/admin/staff/%d' % u.id)
    link = absolute_url('/k/%s' % u.login_token) if (uid and u.login_token and st.flag('login_link')) else ''
    grants = list(M.LeaveGrant.select().where(M.LeaveGrant.user == u).order_by(M.LeaveGrant.granted_on.desc())) if uid else []
    balances = [(t, S.leave_balance(u, t)) for t in S.shift_types(['leave']) if t.paid] if uid else []
    return render('admin/staff_edit.html', u=u, is_new=uid is None, errors=errors, depts=S.departments(),
                  job_roles=list(M.JobRole.select().order_by(M.JobRole.sort)), types=S.shift_types(['work']),
                  link=link, grants=grants, balances=balances, leave_types=S.shift_types(['leave']))


@app.route('/admin/staff/<uid:int>/token', method='POST')
@manager_required
def staff_token(uid):
    u = M.User.get_or_none(M.User.id == uid)
    if not u or not can_manage_user(current_user(), u):
        bottle.abort(404)
    u.login_token = sec.new_token()
    u.session_version += 1
    u.save()
    audit('staff_token', u.login_id)
    flash('個人URLを作り直しました。古いURLは使えなくなりました。')
    redirect('/admin/staff/%d' % uid)


@app.route('/admin/staff/<uid:int>/grant', method='POST')
@manager_required
def staff_grant(uid):
    u = M.User.get_or_none(M.User.id == uid)
    if not u or not can_manage_user(current_user(), u):
        bottle.abort(404)
    if form('delete'):
        M.LeaveGrant.delete().where((M.LeaveGrant.id == form_int('delete')) & (M.LeaveGrant.user == u)).execute()
        flash('付与を削除しました。')
    else:
        lt = M.ShiftType.get_or_none((M.ShiftType.id == form_int('leave_type')) & (M.ShiftType.kind == 'leave'))
        try:
            days = float(form('days'))
        except ValueError:
            days = 0
        gd = parse_date(form('granted_on')) or datetime.date.today()
        if lt and days > 0:
            M.LeaveGrant.create(user=u, leave_type=lt, days=days, granted_on=gd,
                                expires_on=parse_date(form('expires_on')), note=form('note')[:100])
            audit('leave_grant', '%s %s %s日' % (u.login_id, lt.name, days))
            flash('%s を %s 日付与しました。' % (lt.name, form('days')))
        else:
            flash('休暇の種類と日数を入力してください。', 'error')
    redirect('/admin/staff/%d#leave' % uid)


@app.route('/admin/staff/links')
@manager_required
def staff_links():
    me = current_user()
    depts = managed_departments(me)
    q = M.User.select().where(M.User.active == True).order_by(M.User.department, M.User.sort, M.User.kana)  # noqa
    if depts is not None:
        q = q.where(M.User.department.in_(depts))
    ids = set(int(x) for x in query('ids').split(',') if x.isdigit())
    staff = [u for u in q if not ids or u.id in ids]
    for u in staff:
        if not u.login_token:
            u.login_token = sec.new_token()
            u.save()
    return render('admin/staff_links.html', staff=staff, link=lambda u: absolute_url('/k/%s' % u.login_token))


CSV_HEADER = ['職員ID', '氏名', 'ふりがな', 'メール', '部署', '職種', '雇用形態', '権限', '最低日数', '最大日数',
              '連勤上限', '夜勤上限', '最大時間', 'パスワード']


@app.route('/admin/staff/import', method=['GET', 'POST'])
@manager_required
def staff_import():
    result = None
    if request.method == 'POST':
        upload = request.files.get('file')
        if not upload:
            flash('CSVファイルを選んでください。', 'error')
            redirect('/admin/staff/import')
        raw = upload.file.read()
        text = None
        for enc in ('utf-8-sig', 'cp932'):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                pass
        if text is None:
            flash('文字コードを判別できませんでした（UTF-8 か Shift_JIS で保存してください）。', 'error')
            redirect('/admin/staff/import')
        me = current_user()
        depts = dict((d.name, d) for d in S.departments(False))
        roles = dict((j.name, j) for j in M.JobRole.select())
        allowed = managed_departments(me)
        created = updated = 0
        errors = []
        reader = csv.reader(io.StringIO(text))
        next(reader, None)
        for i, row in enumerate(reader, start=2):
            row = (row + [''] * 14)[:14]
            lid, name = row[0].strip(), row[1].strip()
            if not lid or not name:
                continue
            u = M.User.get_or_none(M.User.login_id == lid)
            is_new = u is None
            if is_new:
                u = M.User(login_id=lid, login_token=sec.new_token())
            elif not can_manage_user(me, u):
                errors.append('%d行目: %s は別の部署の職員です' % (i, lid))
                continue
            u.name = name[:50]
            u.kana = row[2].strip()[:50]
            email = row[3].strip()
            if email and not valid_email(email):
                errors.append('%d行目: メールアドレスの形式が正しくないため空欄にしました' % i)
                email = ''
            u.email = email
            dname = row[4].strip()
            if dname:
                if dname not in depts and me.is_admin:
                    depts[dname] = M.Department.create(name=dname, sort=len(depts))
                u.department = depts.get(dname)
            if allowed is not None and u.department_id not in allowed:
                u.department = allowed[0] if allowed else None
            jname = row[5].strip()
            if jname:
                if jname not in roles:
                    roles[jname] = M.JobRole.create(name=jname, sort=len(roles))
                u.job_role = roles[jname]
            u.employment = 'part' if row[6].strip() in ('パート', 'アルバイト', 'part') else 'full'
            r = {'管理者': 'admin', '責任者': 'manager', 'admin': 'admin', 'manager': 'manager'}.get(row[7].strip(), 'staff')
            if r == 'admin' and not me.is_admin:
                r = 'manager'
            if is_new or me.is_admin:
                if not is_new and u.id == me.id and r != 'admin':
                    errors.append('%d行目: 自分自身の管理者権限は外せません' % i)
                else:
                    u.role = r
            for idx, f in zip(range(8, 13), ('min_days', 'max_days', 'max_consecutive', 'max_nights', 'max_hours')):
                v = row[idx].strip()
                setattr(u, f, min(int(v), 9999) if v.isdigit() else None)
            if row[13].strip():
                if config.demo:
                    errors.append('%d行目: デモではパスワードを設定できません' % i)
                elif len(row[13].strip()) < 8:
                    errors.append('%d行目: パスワードが8文字未満のため設定しませんでした' % i)
                else:
                    u.password_hash = sec.hash_password(row[13].strip())
                    if not is_new:
                        u.session_version += 1
            u.save()
            if is_new:
                created += 1
            else:
                updated += 1
        audit('staff_import', '追加%d 更新%d' % (created, updated))
        result = {'created': created, 'updated': updated, 'errors': errors}
    return render('admin/staff_import.html', result=result, header=CSV_HEADER)


@app.route('/admin/staff/export')
@manager_required
def staff_export():
    me = current_user()
    depts = managed_departments(me)
    q = M.User.select().order_by(M.User.department, M.User.sort, M.User.kana)
    if depts is not None:
        q = q.where(M.User.department.in_(depts))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEADER)
    for u in q:
        w.writerow(_csv_row([u.login_id, u.name, u.kana, u.email, u.department.name if u.department else '',
                             u.job_role.name if u.job_role else '', u.employment_label, u.role_label,
                             u.min_days or '', u.max_days or '', u.max_consecutive or '',
                             u.max_nights if u.max_nights is not None else '', u.max_hours or '', '']))
    response.content_type = 'text/csv; charset=utf-8'
    response.set_header('Content-Disposition', 'attachment; filename="staff.csv"')
    return '﻿' + buf.getvalue()


# ------------------------------------------------------------ 休暇・交換の承認
@app.route('/admin/leaves')
@manager_required
def admin_leaves():
    me = current_user()
    depts = managed_departments(me)
    status = query('status') or 'pending'
    q = (M.LeaveRequest.select().join(M.User, on=(M.LeaveRequest.user == M.User.id))
         .order_by(M.LeaveRequest.start_date.desc()))
    if status != 'all':
        q = q.where(M.LeaveRequest.status == status)
    if depts is not None:
        q = q.where(M.User.department.in_(depts))
    items = list(q.limit(200))
    bal = {}
    for lr in items:
        if lr.leave_type.paid:
            bal[lr.id] = S.leave_balance(lr.user, lr.leave_type)
    return render('admin/leaves.html', items=items, status=status, bal=bal)


@app.route('/admin/leaves/<lid:int>/decide', method='POST')
@manager_required
def admin_leave_decide(lid):
    lr = M.LeaveRequest.get_or_none(M.LeaveRequest.id == lid)
    me = current_user()
    if not lr or not can_manage_user(me, lr.user):
        bottle.abort(404)
    if lr.user_id == me.id and not me.is_admin:
        flash('自分の申請は、ほかの責任者か管理者が処理します。', 'error')
        redirect('/admin/leaves')
    decision = form('decision')
    if lr.status not in ('pending',) and decision != 'revoke':
        flash('この申請はすでに処理されています。', 'error')
        redirect('/admin/leaves')
    with M.db.atomic():
        if decision == 'approve':
            lr.status = 'approved'
            S.apply_leave(lr)
        elif decision == 'reject':
            lr.status = 'rejected'
        elif decision == 'revoke' and lr.status == 'approved':
            lr.status = 'cancelled'
            M.Assignment.delete().where((M.Assignment.user == lr.user) & (M.Assignment.shift_type == lr.leave_type) &
                                        (M.Assignment.date >= lr.start_date) & (M.Assignment.date <= lr.end_date)).execute()
        else:
            bottle.abort(400)
        lr.decided_by = current_user()
        lr.decided_at = M.now()
        lr.decision_note = form('note')[:500]
        lr.save()
    label = {'approved': '承認されました', 'rejected': '却下されました', 'cancelled': '取り消されました'}[lr.status]
    notify(lr.user, '%s（%s〜%s）の休暇申請が%s' % (lr.leave_type.name, lr.start_date.strftime('%m/%d'),
                                               lr.end_date.strftime('%m/%d'), label), '/leaves')
    audit('leave_decide', '#%d %s' % (lr.id, lr.status))
    flash('%s さんの申請を処理しました。' % lr.user.name)
    redirect('/admin/leaves')


@app.route('/admin/exchanges')
@manager_required
def admin_exchanges():
    me = current_user()
    depts = managed_departments(me)
    status = query('status') or 'accepted'
    q = (M.Exchange.select().join(M.User, on=(M.Exchange.requester == M.User.id))
         .order_by(M.Exchange.date.desc()))
    if status != 'all':
        q = q.where(M.Exchange.status == status)
    if depts is not None:
        q = q.where(M.User.department.in_(depts))
    return render('admin/exchanges.html', items=list(q.limit(200)), status=status)


@app.route('/admin/exchanges/<eid:int>/decide', method='POST')
@manager_required
def admin_exchange_decide(eid):
    ex = M.Exchange.get_or_none(M.Exchange.id == eid)
    me = current_user()
    if not ex or not can_manage_user(me, ex.requester) or ex.status != 'accepted':
        flash('この依頼は処理できません。', 'error')
        redirect('/admin/exchanges')
    if not me.is_admin and me.id in (ex.requester_id, ex.responder_id):
        flash('自分が関わる交換・代行は、ほかの責任者か管理者が処理します。', 'error')
        redirect('/admin/exchanges')
    if ex.responder_id and not can_manage_user(me, ex.responder):
        flash('相手の職員を管理する権限がないため処理できません。', 'error')
        redirect('/admin/exchanges')
    if form('decision') == 'approve':
        with M.db.atomic():
            err = S.apply_exchange(ex)
            if err:
                flash(err, 'error')
                redirect('/admin/exchanges')
            ex.status = 'done'
            ex.decided_by = current_user()
            ex.decided_at = M.now()
            ex.save()
        for u in (ex.requester, ex.responder):
            notify(u, '%s の%sが承認され、シフトに反映されました' % (ex.date.strftime('%m/%d'), ex.kind_label), '/shifts')
    else:
        ex.status = 'rejected'
        ex.decided_by = current_user()
        ex.decided_at = M.now()
        ex.save()
        for u in (ex.requester, ex.responder):
            notify(u, '%s の%sは承認されませんでした' % (ex.date.strftime('%m/%d'), ex.kind_label), '/exchanges')
    audit('exchange_decide', '#%d %s' % (ex.id, ex.status))
    flash('処理しました。')
    redirect('/admin/exchanges')


# ------------------------------------------------------------ マスタ（管理者のみ）
@app.route('/admin/shift-types', method=['GET', 'POST'])
@admin_required
def shift_types_page():
    error = None
    if request.method == 'POST':
        tid = form_int('id')
        if form('delete') and tid:
            t = M.ShiftType.get_or_none(M.ShiftType.id == tid)
            if t:
                used = M.Assignment.select().where(M.Assignment.shift_type == t).exists()
                if used:
                    t.active = False
                    t.save()
                    flash('「%s」はシフトで使われているため、非表示にしました。' % t.name)
                else:
                    t.delete_instance()
                    flash('「%s」を削除しました。' % t.name)
            redirect('/admin/shift-types')
        t = M.ShiftType.get_or_none(M.ShiftType.id == tid) if tid else M.ShiftType()
        s, e = form('start_time'), form('end_time')
        if not form('code') or not form('name'):
            error = '記号と名称は必須です。'
        elif (s or e) and not (valid_time(s) and valid_time(e)):
            error = '時刻は 08:30 のように入力してください。'
        else:
            t.code = form('code')[:3]
            t.name = form('name')[:30]
            t.kind = form('kind') if form('kind') in ('work', 'off', 'leave') else 'work'
            t.start_time = s or None
            t.end_time = e or None
            t.break_minutes = form_int('break_minutes', 0) or 0
            color = form('color')
            t.color = color if COLOR_RE.match(color) else '#2b4c7e'
            t.is_night = form_bool('is_night')
            t.requestable = form_bool('requestable') and t.kind == 'work'
            t.paid = form_bool('paid') and t.kind == 'leave'
            nt = form_int('next_type')
            if nt and not M.ShiftType.select().where(M.ShiftType.id == nt).exists():
                nt = None
            t.next_type = nt if nt and nt != t.id else None

            t.sort = form_int('sort', 0) or 0
            t.active = True
            t.save()
            audit('shift_type_save', t.name)
            flash('勤務区分「%s」を保存しました。' % t.name)
            redirect('/admin/shift-types')
    return render('admin/shift_types.html', types=S.shift_types(active_only=False), error=error,
                  edit=M.ShiftType.get_or_none(M.ShiftType.id == query_int('edit')) if query_int('edit') else None)


def _simple_master(model, title, path, template_key):
    error = None
    if request.method == 'POST':
        iid = form_int('id')
        if form('delete') and iid:
            obj = model.get_or_none(model.id == iid)
            if obj:
                obj.active = False
                obj.save()
                flash('「%s」を非表示にしました。' % obj.name)
            redirect(path)
        if form('restore') and iid:
            model.update(active=True).where(model.id == iid).execute()
            redirect(path)
        name = form('name')
        if not name:
            error = '名称を入力してください。'
        else:
            obj = model.get_or_none(model.id == iid) if iid else model()
            obj.name = name[:50]
            obj.sort = form_int('sort', 0) or 0
            obj.active = True
            obj.save()
            audit('%s_save' % template_key, name)
            flash('「%s」を保存しました。' % name)
            redirect(path)
    items = list(model.select().order_by(model.active.desc(), model.sort, model.id))
    counts = {}
    for it in items:
        if model is M.Department:
            counts[it.id] = M.User.select().where((M.User.department == it) & (M.User.active == True)).count()  # noqa
        else:
            counts[it.id] = M.User.select().where((M.User.job_role == it) & (M.User.active == True)).count()  # noqa
    return render('admin/simple_master.html', items=items, title=title, path=path, error=error, counts=counts)


@app.route('/admin/departments', method=['GET', 'POST'])
@admin_required
def departments_page():
    return _simple_master(M.Department, st.get('dept_label') or '部署', '/admin/departments', 'department')


@app.route('/admin/job-roles', method=['GET', 'POST'])
@admin_required
def job_roles_page():
    return _simple_master(M.JobRole, '職種', '/admin/job-roles', 'job_role')


@app.route('/admin/needs', method=['GET', 'POST'])
@manager_required
def needs_page():
    me = current_user()
    depts = S.departments()
    allowed = managed_departments(me)
    if allowed is not None:
        depts = [d for d in depts if d.id in allowed]
    dept_id = query_int('dept') or form_int('dept') or (depts[0].id if depts else None)
    if allowed is not None and dept_id not in allowed:
        bottle.abort(403)
    types = S.shift_types(['work'])
    if request.method == 'POST':
        with M.db.atomic():
            q = M.Need.delete()
            q = q.where(M.Need.department == dept_id) if dept_id else q.where(M.Need.department.is_null())
            q.execute()
            for t in types:
                for wd in range(8):
                    c = form_int('n_%d_%d' % (t.id, wd), 0) or 0
                    if c:
                        M.Need.create(department=dept_id, shift_type=t, weekday=wd, count=c)
        audit('needs_save', 'dept=%s' % dept_id)
        flash('必要人数を保存しました。')
        redirect('/admin/needs', dept=dept_id)
    q = M.Need.select()
    q = q.where(M.Need.department == dept_id) if dept_id else q.where(M.Need.department.is_null())
    grid = dict(((n.shift_type_id, n.weekday), n.count) for n in q)
    return render('admin/needs.html', depts=depts, dept_id=dept_id, types=types, grid=grid)


@app.route('/admin/closed-days', method=['GET', 'POST'])
@manager_required
def closed_days_page():
    if request.method == 'POST':
        if form('delete'):
            M.ClosedDay.delete().where(M.ClosedDay.id == form_int('delete')).execute()
            flash('休業日を削除しました。')
        else:
            sd = parse_date(form('start_date'))
            ed = parse_date(form('end_date')) or sd
            if not sd or ed < sd or (ed - sd).days > 40:
                flash('日付を正しく入力してください（最大40日分）。', 'error')
            else:
                for d in S.daterange(sd, ed):
                    M.ClosedDay.insert(date=d, name=form('name')[:30]).on_conflict_replace().execute()
                audit('closed_day', '%s〜%s %s' % (sd, ed, form('name')))
                flash('休業日を登録しました。')
        redirect('/admin/closed-days')
    today = datetime.date.today()
    items = list(M.ClosedDay.select().where(M.ClosedDay.date >= today - datetime.timedelta(days=31)).order_by(M.ClosedDay.date))
    from .holidays import holidays_of_year
    hol = sorted(list(holidays_of_year(today.year).items()) + list(holidays_of_year(today.year + 1).items()))
    hol = [(d, n) for d, n in hol if d >= today][:20]
    return render('admin/closed_days.html', items=items, hol=hol)


# ------------------------------------------------------------ 設定・ログ・バックアップ
@app.route('/admin/settings', method=['GET', 'POST'])
@admin_required
def settings_page():
    if request.method == 'POST':
        vals = {
            'facility_name': form('facility_name')[:100],
            'dept_label': form('dept_label')[:10] or '部署',
            'week_start': '0' if form('week_start') == '0' else '6',
        }
        for k in ('login_password', 'login_link', 'exchange_enabled', 'exchange_approval', 'leave_enabled',
                  'staff_view_all'):
            vals[k] = '1' if form_bool(k) else '0'
        st.set_many(vals)
        audit('settings_save', json.dumps(vals, ensure_ascii=False))
        flash('設定を保存しました。')
        redirect('/admin/settings')
    from . import mailer
    return render('admin/settings.html', mail_enabled=mailer.enabled(), db_path=config.db_path,
                  db_size=os.path.getsize(config.db_path) if os.path.exists(config.db_path) else 0)


@app.route('/admin/audit')
@admin_required
def audit_page():
    page = max(1, query_int('page', 1) or 1)
    q = M.AuditLog.select().order_by(M.AuditLog.id.desc())
    if query('q'):
        kw = query('q')
        q = q.where((M.AuditLog.action.contains(kw)) | (M.AuditLog.detail.contains(kw)))
    items = list(q.paginate(page, 100))
    return render('admin/audit.html', items=items, page=page, q=query('q'))


@app.route('/admin/backup')
@admin_required
def backup():
    if config.demo:
        bottle.abort(403, 'デモではバックアップをダウンロードできません。')
    import sqlite3
    fd, tmp = tempfile.mkstemp(suffix='.sqlite3')
    os.close(fd)
    src = sqlite3.connect(config.db_path)
    dst = sqlite3.connect(tmp)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    with open(tmp, 'rb') as f:
        data = f.read()
    os.remove(tmp)
    audit('backup_download', '%d bytes' % len(data))
    response.content_type = 'application/octet-stream'
    response.set_header('Content-Disposition', 'attachment; filename="shiftnote_%s.sqlite3"' %
                        datetime.datetime.now().strftime('%Y%m%d_%H%M'))
    return data

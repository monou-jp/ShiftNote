# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""職員向け画面：ホーム・希望提出・シフト閲覧・休暇・交換・お知らせ"""
import datetime
import json

import bottle
from bottle import request

from . import models as M
from . import services as S
from . import settings as st
from .web import (app, render, redirect, form, form_int, query, parse_date,
                  current_user, login_required, flash, notify, audit, valid_time)


def _week_order():
    ws = int(st.get('week_start') or 6)
    return [(ws + i) % 7 for i in range(7)]


def calendar_weeks(start, end):
    """カレンダー表示用に週ごとの日付（範囲外は None）を返す"""
    order = _week_order()
    first = start - datetime.timedelta(days=order.index(start.weekday()))
    weeks = []
    d = first
    while d <= end:
        week = []
        for _ in range(7):
            week.append(d if start <= d <= end else None)
            d += datetime.timedelta(days=1)
        weeks.append(week)
    return weeks


# ------------------------------------------------------------ ホーム
@app.route('/')
@login_required
def home():
    user = current_user()
    today = datetime.date.today()
    periods = []
    for p in S.open_periods_for(user):
        if p.status in ('open', 'closed') or (p.status == 'published' and p.end_date >= today):
            sub = M.Submission.get_or_none((M.Submission.period == p) & (M.Submission.user == user))
            periods.append((p, sub))
    upcoming, _ = S.visible_assignments(user, today, today + datetime.timedelta(days=13))
    notes = list(M.Notification.select().where(M.Notification.user == user)
                 .order_by(M.Notification.created_at.desc()).limit(5))
    pending_offers = _offers_for(user)
    return render('staff/home.html', periods=periods, upcoming=upcoming,
                  days=[today + datetime.timedelta(days=i) for i in range(14)],
                  notes=notes, offers=pending_offers)


# ------------------------------------------------------------ 希望提出
@app.route('/requests')
@login_required
def request_list():
    user = current_user()
    rows = []
    for p in S.open_periods_for(user):
        sub = M.Submission.get_or_none((M.Submission.period == p) & (M.Submission.user == user))
        rows.append((p, sub))
    return render('staff/request_list.html', rows=rows)


def _serialize_requests(reqs):
    out = {}
    for d, r in reqs.items():
        out[d.isoformat()] = {'k': r.kind, 't': r.shift_type_id, 'f': r.time_from or '',
                              'to': r.time_to or '', 's': r.strong, 'n': r.note}
    return out


@app.route('/requests/<pid:int>', method=['GET', 'POST'])
@login_required
def request_edit(pid):
    user = current_user()
    period = M.Period.get_or_none(M.Period.id == pid)
    if not period or not period.covers_user(user) or period.status == 'draft':
        bottle.abort(404, 'この募集は見つかりません。')
    sub = M.Submission.get_or_none((M.Submission.period == period) & (M.Submission.user == user))
    mine = S.requests_map(period, [user]).get(user.id, {})
    types = [t for t in S.shift_types(['work']) if t.requestable]
    allowed = user.allowed_type_ids()
    if allowed:
        types = [t for t in types if t.id in allowed]
    error = None

    if request.method == 'POST':
        if not period.is_accepting():
            flash('締切を過ぎたため保存できませんでした。変更が必要な場合は責任者に連絡してください。', 'error')
            redirect('/requests/%d' % pid)
        try:
            payload = json.loads(request.forms.getunicode('payload') or '{}')
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        valid_dates = set(d.isoformat() for d in period.dates())
        type_ids = set(t.id for t in types)
        rows = []
        off_count = 0
        for ds, v in payload.items():
            if ds not in valid_dates or not isinstance(v, dict):
                continue
            kind = v.get('k')
            if kind not in ('off', 'avail', 'shift'):
                continue
            tid = v.get('t') if kind == 'shift' else None
            if kind == 'shift' and tid not in type_ids:
                continue
            tf = str(v.get('f') or '').strip()
            tt = str(v.get('to') or '').strip()
            if kind != 'avail' or not (valid_time(tf) and valid_time(tt)):
                tf = tt = None
            if kind == 'off':
                off_count += 1
            rows.append(dict(period=period, user=user, date=parse_date(ds), kind=kind, shift_type=tid,
                             time_from=tf, time_to=tt, strong=bool(v.get('s')) and kind == 'off',
                             note=str(v.get('n') or '')[:100]))
        if period.max_off and off_count > period.max_off:
            error = '休み希望は %d 日までです（今 %d 日選んでいます）。' % (period.max_off, off_count)
        else:
            submit = form('action') == 'submit'
            with M.db.atomic():
                M.Request.delete().where((M.Request.period == period) & (M.Request.user == user)).execute()
                for i in range(0, len(rows), 100):
                    M.Request.insert_many(rows[i:i + 100]).execute()
                if not sub:
                    sub = M.Submission(period=period, user=user)
                dd = form_int('desired_days')
                sub.desired_days = dd if dd is not None and 0 < dd <= len(period.dates()) else None
                sub.comment = form('comment')[:1000]
                sub.updated_at = M.now()
                if submit:
                    sub.submitted_at = M.now()
                sub.save()
            if submit:
                flash('「%s」の希望を提出しました。締切までは何度でも直せます。' % period.title)
            else:
                flash('下書きを保存しました。まだ提出されていません。')
            redirect('/requests/%d' % pid)
        mine_data = dict((k, v) for k, v in payload.items() if isinstance(v, dict))
    else:
        mine_data = _serialize_requests(mine)

    has_prev = False
    for pp in M.Period.select().where(M.Period.end_date < period.start_date).order_by(M.Period.end_date.desc()).limit(3):
        if pp.covers_user(user) and M.Request.select().where((M.Request.period == pp) & (M.Request.user == user)).exists():
            has_prev = True
            break
    closed = S.closed_days(period.start_date, period.end_date)
    types_map = dict((t.id, {'code': t.code, 'name': t.name, 'color': t.color, 'fg': t.text_color(),
                             'time': t.time_label}) for t in types)
    return render('staff/request_edit.html', types_map=types_map, period=period, sub=sub, types=types,
                  weeks=calendar_weeks(period.start_date, period.end_date), week_order=_week_order(),
                  mine=mine_data, accepting=period.is_accepting(), error=error, closed=closed,
                  has_prev=has_prev)


@app.route('/requests/<pid:int>/previous.json')
@login_required
def request_previous(pid):
    """前回の希望を曜日単位で返す（「前回と同じ曜日パターン」ボタン用）"""
    user = current_user()
    period = M.Period.get_or_none(M.Period.id == pid)
    if not period or not period.covers_user(user) or period.status == 'draft':
        bottle.abort(404)
    prev = (M.Period.select().where(M.Period.end_date < period.start_date).order_by(M.Period.end_date.desc()))
    for pp in prev:
        if not pp.covers_user(user):
            continue
        reqs = S.requests_map(pp, [user]).get(user.id, {})
        if not reqs:
            continue
        # 曜日ごとに最も多い希望を採用
        tally = {}
        for d, r in reqs.items():
            key = (r.kind, r.shift_type_id, r.time_from or '', r.time_to or '')
            tally.setdefault(d.weekday(), {}).setdefault(key, 0)
            tally[d.weekday()][key] += 1
        weeks_in = {}
        for d in pp.dates():
            weeks_in[d.weekday()] = weeks_in.get(d.weekday(), 0) + 1
        out = {}
        for d in period.dates():
            wd = d.weekday()
            if wd not in tally:
                continue
            key, cnt = max(tally[wd].items(), key=lambda kv: kv[1])
            if cnt * 2 < weeks_in.get(wd, 1):  # 半分以上の週で同じ希望なら採用
                continue
            out[d.isoformat()] = {'k': key[0], 't': key[1], 'f': key[2], 'to': key[3], 's': False, 'n': ''}
        return out
    return {}


# ------------------------------------------------------------ シフト閲覧
def _month_arg():
    today = datetime.date.today()
    ym = query('m')
    try:
        y, m = [int(x) for x in ym.split('-')]
        if not 2000 <= y <= 2100:
            raise ValueError
        return datetime.date(y, m, 1)
    except (ValueError, AttributeError):
        return today.replace(day=1)


@app.route('/shifts')
@login_required
def my_shifts():
    user = current_user()
    first = _month_arg()
    start, end = S.month_bounds(first.year, first.month)
    cells, periods = S.visible_assignments(user, start, end)
    stats = S.user_stats(user, cells, start, end)
    prev_m = (first - datetime.timedelta(days=1)).replace(day=1)
    next_m = (end + datetime.timedelta(days=1))
    return render('staff/shifts.html', cells=cells, weeks=calendar_weeks(start, end), week_order=_week_order(),
                  first=first, prev_m=prev_m, next_m=next_m, stats=stats, published=bool(periods),
                  start=start, end=end)


@app.route('/shifts/team')
@login_required
def team_shifts():
    user = current_user()
    if not st.flag('staff_view_all') and not user.is_manager:
        bottle.abort(403, '全員のシフト表は公開されていません。')
    first = _month_arg()
    start, end = S.month_bounds(first.year, first.month)
    periods = S.published_periods_for(user, start, end)
    users = S.staff_of(user.department_id) if user.department_id else [user]
    amap = S.assignments_map(users, start, end)
    dates = list(S.daterange(start, end))
    visible = set(d for d in dates if S.is_published(user, d, periods))
    prev_m = (first - datetime.timedelta(days=1)).replace(day=1)
    next_m = end + datetime.timedelta(days=1)
    return render('staff/team.html', users=users, amap=amap, dates=dates, visible=visible, first=first,
                  prev_m=prev_m, next_m=next_m, closed=S.closed_days(start, end))


# ------------------------------------------------------------ 休暇
@app.route('/leaves', method=['GET', 'POST'])
@login_required
def leaves():
    user = current_user()
    if not st.flag('leave_enabled'):
        bottle.abort(404, '休暇申請は使われていません。')
    leave_types = S.shift_types(['leave'])
    error = None
    if request.method == 'POST':
        lt = M.ShiftType.get_or_none((M.ShiftType.id == form_int('leave_type')) & (M.ShiftType.kind == 'leave'))
        sd = parse_date(form('start_date'))
        ed = parse_date(form('end_date')) or sd
        part = form('part') if form('part') in ('full', 'am', 'pm') else 'full'
        if not lt or not sd:
            error = '休暇の種類と日付を選んでください。'
        elif ed < sd:
            error = '終了日は開始日以降にしてください。'
        elif (ed - sd).days > 60:
            error = '一度に申請できるのは60日までです。'
        elif part != 'full' and ed != sd:
            error = '半休は1日だけ申請できます。'
        else:
            dup = M.LeaveRequest.select().where(
                (M.LeaveRequest.user == user) & (M.LeaveRequest.status.in_(['pending', 'approved'])) &
                (M.LeaveRequest.start_date <= ed) & (M.LeaveRequest.end_date >= sd)).exists()
            if dup:
                error = 'その期間にはすでに申請があります。'
            else:
                days = S.leave_days(sd, ed, part)
                bal = S.leave_balance(user, lt) if lt.paid else None
                if bal is not None and days > bal['remaining']:
                    flash('残日数（%s日）を超えています。申請は送りましたが、承認されない場合があります。'
                          % _n(bal['remaining']), 'warn')
                lr = M.LeaveRequest.create(user=user, leave_type=lt, start_date=sd, end_date=ed, part=part,
                                           days=days, reason=form('reason')[:500])
                for m in _approvers(user):
                    notify(m, '%s さんから休暇申請（%s %s）' % (user.name, lt.name, sd.strftime('%m/%d')),
                           '/admin/leaves')
                audit('leave_request', '#%d %s %s〜%s' % (lr.id, lt.name, sd, ed))
                flash('休暇を申請しました。承認されると通知が届きます。')
                redirect('/leaves')
    mine = list(M.LeaveRequest.select().where(M.LeaveRequest.user == user)
                .order_by(M.LeaveRequest.start_date.desc()).limit(50))
    balances = [(t, S.leave_balance(user, t)) for t in leave_types if t.paid]
    return render('staff/leaves.html', leave_types=leave_types, mine=mine, balances=balances, error=error,
                  f=request.forms.decode() if request.method == 'POST' else {})


def _n(v):
    return str(int(v)) if float(v).is_integer() else str(v)


@app.route('/leaves/<lid:int>/cancel', method='POST')
@login_required
def leave_cancel(lid):
    if not st.flag('leave_enabled'):
        bottle.abort(404, '休暇申請は使われていません。')
    user = current_user()

    lr = M.LeaveRequest.get_or_none((M.LeaveRequest.id == lid) & (M.LeaveRequest.user == user))
    if not lr or lr.status != 'pending':
        flash('この申請は取り消せません。承認済みの休暇を取り消す場合は責任者に連絡してください。', 'error')
    else:
        lr.status = 'cancelled'
        lr.save()
        flash('申請を取り消しました。')
    redirect('/leaves')


def _approvers(user):
    q = M.User.select().where((M.User.active == True) & (M.User.role.in_(['admin', 'manager'])))  # noqa
    out = []
    for m in q:
        if m.id == user.id:
            continue
        if m.is_admin or (m.department_id and m.department_id == user.department_id):
            out.append(m)
    return out


# ------------------------------------------------------------ 交換・代行
def _offers_for(user):
    q = (M.Exchange.select().where((M.Exchange.status == 'open') & (M.Exchange.requester != user) &
                                   (M.Exchange.date >= datetime.date.today()))
         .order_by(M.Exchange.date))
    out = []
    for ex in q:
        if ex.target_id == user.id or (ex.target_id is None and ex.requester.department_id == user.department_id):
            out.append(ex)
    return out


def _my_work_days(user, days_ahead=62):
    today = datetime.date.today()
    cells, _ = S.visible_assignments(user, today + datetime.timedelta(days=1), today + datetime.timedelta(days=days_ahead))
    return [(d, a) for d, a in sorted(cells.items()) if a.shift_type.kind == 'work']


@app.route('/exchanges')
@login_required
def exchanges():
    user = current_user()
    if not st.flag('exchange_enabled'):
        bottle.abort(404, '交換・代行は使われていません。')
    mine = list(M.Exchange.select().where(M.Exchange.requester == user).order_by(M.Exchange.created_at.desc()).limit(30))
    taken = list(M.Exchange.select().where(M.Exchange.responder == user).order_by(M.Exchange.created_at.desc()).limit(30))
    colleagues = [u for u in S.staff_of(user.department_id) if u.id != user.id] if user.department_id else []
    offers = _offers_for(user)
    my_days = _my_work_days(user)
    # 交換に応じる場合に差し出せる自分の勤務日（依頼者がその日空いているもの）
    offer_days = {}
    for ex in offers:
        if ex.kind == 'swap':
            offer_days[ex.id] = [(d, a) for d, a in my_days if d != ex.date and S.can_take(ex.requester, d)]
    return render('staff/exchanges.html', mine=mine, taken=taken, offers=offers, colleagues=colleagues,
                  my_days=my_days, offer_days=offer_days, preset_date=query('date'))


def _require_exchange():
    if not st.flag('exchange_enabled'):
        bottle.abort(404, '交換・代行は使われていません。')


@app.route('/exchanges/new', method='POST')
@login_required
def exchange_new():
    _require_exchange()
    user = current_user()
    d = parse_date(form('date'))
    kind = 'swap' if form('kind') == 'swap' else 'cover'
    valid = dict(_my_work_days(user))
    if not d or d not in valid:
        flash('依頼できるのは、公開済みで今後の自分の勤務日だけです。', 'error')
        redirect('/exchanges')
    if M.Exchange.select().where((M.Exchange.requester == user) & (M.Exchange.date == d) &
                                 (M.Exchange.status.in_(['open', 'accepted']))).exists():
        flash('その日はすでに依頼を出しています。', 'error')
        redirect('/exchanges')
    target = None
    tid = form_int('target')
    if tid:
        target = M.User.get_or_none((M.User.id == tid) & (M.User.department == user.department_id))
    ex = M.Exchange.create(requester=user, date=d, kind=kind, target=target, message=form('message')[:300])
    label = '交換' if kind == 'swap' else '代行'
    msg = '%s さんが %s（%s）の%sを依頼しています' % (user.name, d.strftime('%m/%d'), valid[d].shift_type.name, label)
    recipients = [target] if target else [u for u in S.staff_of(user.department_id) if u.id != user.id]
    for r in recipients:
        notify(r, msg, '/exchanges')
    audit('exchange_request', '#%d %s %s' % (ex.id, d, label))
    flash('%sの依頼を出しました。引き受ける人が現れると通知が届きます。' % label)
    redirect('/exchanges')


@app.route('/exchanges/<eid:int>/accept', method='POST')
@login_required
def exchange_accept(eid):
    _require_exchange()
    user = current_user()
    ex = M.Exchange.get_or_none(M.Exchange.id == eid)
    if not ex or ex not in _offers_for(user):
        flash('この依頼はすでに締め切られています。', 'error')
        redirect('/exchanges')
    if not S.can_take(user, ex.date):
        flash('%s にはすでに勤務が入っているため引き受けられません。' % ex.date.strftime('%m/%d'), 'error')
        redirect('/exchanges')
    if ex.kind == 'swap':
        sd = parse_date(form('swap_date'))
        mine = dict(_my_work_days(user))
        if not sd or sd == ex.date or sd not in mine or not S.can_take(ex.requester, sd):
            flash('交換に出す自分の勤務日を選んでください。', 'error')
            redirect('/exchanges')
        ex.swap_date = sd
    ex.responder = user
    ex.responded_at = M.now()
    if st.flag('exchange_approval'):
        ex.status = 'accepted'
        ex.save()
        notify(ex.requester, '%s さんが %s の依頼を引き受けました（承認待ち）' % (user.name, ex.date.strftime('%m/%d')), '/exchanges')
        for m in _approvers(ex.requester):
            notify(m, '交換・代行の承認待ちがあります（%s → %s）' % (ex.requester.name, user.name), '/admin/exchanges')
        flash('引き受けました。責任者が承認するとシフトに反映されます。')
    else:
        with M.db.atomic():
            err = S.apply_exchange(ex)
            if err:
                flash(err, 'error')
                redirect('/exchanges')
            ex.status = 'done'
            ex.save()
        notify(ex.requester, '%s さんが %s の依頼を引き受け、シフトに反映されました' % (user.name, ex.date.strftime('%m/%d')), '/shifts')
        flash('引き受けました。シフトに反映されています。')
    audit('exchange_accept', '#%d' % ex.id)
    redirect('/exchanges')


@app.route('/exchanges/<eid:int>/cancel', method='POST')
@login_required
def exchange_cancel(eid):
    user = current_user()
    ex = M.Exchange.get_or_none((M.Exchange.id == eid) & (M.Exchange.requester == user))
    if ex and ex.status in ('open', 'accepted'):
        ex.status = 'cancelled'
        ex.save()
        if ex.responder:
            notify(ex.responder, '%s さんが %s の依頼を取り消しました' % (user.name, ex.date.strftime('%m/%d')), '/exchanges')
        flash('依頼を取り消しました。')
    redirect('/exchanges')


# ------------------------------------------------------------ お知らせ
@app.route('/notifications')
@login_required
def notifications():
    user = current_user()
    items = list(M.Notification.select().where(M.Notification.user == user)
                 .order_by(M.Notification.created_at.desc()).limit(100))
    html = render('staff/notifications.html', items=items)
    M.Notification.update(is_read=True).where((M.Notification.user == user) &
                                               (M.Notification.is_read == False)).execute()  # noqa: E712
    return html


@app.route('/notifications/<nid:int>')
@login_required
def notification_open(nid):
    user = current_user()
    n = M.Notification.get_or_none((M.Notification.id == nid) & (M.Notification.user == user))
    if not n:
        redirect('/notifications')
    n.is_read = True
    n.save()
    redirect(n.link or '/notifications')

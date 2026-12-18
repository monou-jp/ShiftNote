# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""画面をまたいで使う業務ロジック"""
import datetime
from collections import defaultdict

from peewee import fn

from . import models as M
from .holidays import is_holiday


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += datetime.timedelta(days=1)


def month_bounds(year, month):
    start = datetime.date(year, month, 1)
    if month == 12:
        end = datetime.date(year + 1, 1, 1) - datetime.timedelta(days=1)
    else:
        end = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)
    return start, end


def shift_types(kinds=None, active_only=True):
    q = M.ShiftType.select().order_by(M.ShiftType.sort, M.ShiftType.id)
    if active_only:
        q = q.where(M.ShiftType.active == True)  # noqa: E712
    if kinds:
        q = q.where(M.ShiftType.kind.in_(kinds))
    return list(q)


def departments(active_only=True):
    q = M.Department.select().order_by(M.Department.sort, M.Department.id)
    if active_only:
        q = q.where(M.Department.active == True)  # noqa: E712
    return list(q)


def staff_of(department_id=None, include_inactive=False):
    q = M.User.select().order_by(M.User.sort, M.User.kana, M.User.id)
    if not include_inactive:
        q = q.where(M.User.active == True)  # noqa: E712
    if department_id:
        q = q.where(M.User.department == department_id)
    return list(q)


def closed_days(start, end):
    return dict((c.date, c.name) for c in M.ClosedDay.select().where(
        (M.ClosedDay.date >= start) & (M.ClosedDay.date <= end)))


def need_weekday(d, closed):
    """必要人数の曜日キー（祝日・休業日は 7）"""
    if d in closed or is_holiday(d):
        return 7
    return d.weekday()


def needs_for(department_id, dates):
    """{(date, shift_type_id): count}"""
    if not dates:
        return {}
    closed = closed_days(dates[0], dates[-1])
    q = M.Need.select()
    if department_id:
        q = q.where(M.Need.department == department_id)
    # 部署を指定しない（全体の）募集では、全部署の必要人数を合計する
    base = defaultdict(int)
    for n in q:
        base[(n.weekday, n.shift_type_id)] += n.count
    type_ids = set(t for (_w, t) in base)
    out = {}
    for d in dates:
        wd = need_weekday(d, closed)
        for t in type_ids:
            out[(d, t)] = base.get((wd, t), 0)
    dq = M.DateNeed.select().where((M.DateNeed.date >= dates[0]) & (M.DateNeed.date <= dates[-1]))
    dq = dq.where(M.DateNeed.department == department_id) if department_id else dq.where(M.DateNeed.department.is_null())
    for dn in dq:
        out[(dn.date, dn.shift_type_id)] = dn.count
    return out


def period_staff(period):
    return staff_of(period.department_id)


def requests_map(period, users=None):
    """{user_id: {date: Request}}"""
    q = M.Request.select().where(M.Request.period == period)
    if users is not None:
        q = q.where(M.Request.user.in_([u.id for u in users]))
    out = defaultdict(dict)
    for r in q:
        out[r.user_id][r.date] = r
    return out


def assignments_map(users, start, end):
    """{user_id: {date: Assignment}}"""
    out = defaultdict(dict)
    if not users:
        return out
    q = (M.Assignment.select(M.Assignment, M.ShiftType).join(M.ShiftType)
         .where((M.Assignment.user.in_([u.id for u in users])) &
                (M.Assignment.date >= start) & (M.Assignment.date <= end)))
    for a in q:
        out[a.user_id][a.date] = a
    return out


def published_periods_for(user, start, end):
    q = M.Period.select().where((M.Period.status == 'published') &
                                (M.Period.start_date <= end) & (M.Period.end_date >= start))
    return [p for p in q if p.covers_user(user)]


def is_published(user, d, periods=None):
    if periods is None:
        periods = published_periods_for(user, d, d)
    return any(p.start_date <= d <= p.end_date for p in periods)


def visible_assignments(user, start, end):
    """職員本人に見せてよい（公開済み期間の）シフト {date: Assignment}"""
    periods = published_periods_for(user, start, end)
    amap = assignments_map([user], start, end).get(user.id, {})
    return dict((d, a) for d, a in amap.items() if is_published(user, d, periods)), periods


def user_stats(user, amap_for_user, start, end):
    days = nights = minutes = 0
    by_type = defaultdict(int)
    for d, a in amap_for_user.items():
        if not (start <= d <= end):
            continue
        t = a.shift_type
        by_type[t.id] += 1
        if t.kind == 'work':
            days += 1
            minutes += t.minutes()
            if t.is_night:
                nights += 1
    return {'days': days, 'nights': nights, 'hours': round(minutes / 60.0, 1), 'by_type': by_type}


def max_consecutive(amap_for_user, start, end):
    best = cur = 0
    for d in daterange(start, end):
        a = amap_for_user.get(d)
        if a and a.shift_type.kind == 'work':
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def set_assignment(user, d, shift_type, locked=True, note=''):
    """セルを設定。shift_type=None で削除"""
    existing = M.Assignment.get_or_none((M.Assignment.user == user) & (M.Assignment.date == d))
    if shift_type is None:
        if existing:
            existing.delete_instance()
        return None
    if existing:
        existing.shift_type = shift_type
        existing.locked = locked
        existing.note = note
        existing.updated_at = M.now()
        existing.save()
        return existing
    return M.Assignment.create(user=user, date=d, shift_type=shift_type, locked=locked, note=note)


# ------------------------------------------------------------ 休暇
def leave_days(start, end, part):
    if part in ('am', 'pm'):
        return 0.5
    return float((end - start).days + 1)


def leave_balance(user, leave_type, today=None):
    """有効な付与日数の合計 - 承認済み取得日数（付与日以降）"""
    today = today or datetime.date.today()
    grants = list(M.LeaveGrant.select().where(
        (M.LeaveGrant.user == user) & (M.LeaveGrant.leave_type == leave_type) &
        ((M.LeaveGrant.expires_on.is_null()) | (M.LeaveGrant.expires_on >= today))))
    if not grants:
        return None
    total = sum(g.days for g in grants)
    since = min(g.granted_on for g in grants)
    used = (M.LeaveRequest.select(fn.SUM(M.LeaveRequest.days))
            .where((M.LeaveRequest.user == user) & (M.LeaveRequest.leave_type == leave_type) &
                   (M.LeaveRequest.status == 'approved') & (M.LeaveRequest.start_date >= since))
            .scalar()) or 0
    return {'granted': total, 'used': used, 'remaining': total - used}


def apply_leave(lr):
    note = '' if lr.part == 'full' else lr.part_label
    for d in daterange(lr.start_date, lr.end_date):
        set_assignment(lr.user, d, lr.leave_type, locked=True, note=note)


# ------------------------------------------------------------ 交換・代行
def can_take(user, d):
    """その日に勤務を引き受けられるか（勤務が入っていない）"""
    a = M.Assignment.get_or_none((M.Assignment.user == user) & (M.Assignment.date == d))
    return a is None or a.shift_type.kind == 'off'


def apply_exchange(ex):
    """交換・代行を確定シフトに反映。問題があればエラーメッセージを返す"""
    req_a = M.Assignment.get_or_none((M.Assignment.user == ex.requester) & (M.Assignment.date == ex.date))
    if not req_a or req_a.shift_type.kind != 'work':
        return '依頼者の %s の勤務が見つかりません。' % ex.date
    responder = ex.responder
    if not can_take(responder, ex.date):
        return '%s さんは %s にすでに勤務があります。' % (responder.name, ex.date)
    t1 = req_a.shift_type
    if ex.kind == 'swap':
        res_a = M.Assignment.get_or_none((M.Assignment.user == responder) & (M.Assignment.date == ex.swap_date))
        if not res_a or res_a.shift_type.kind != 'work':
            return '%s さんの %s の勤務が見つかりません。' % (responder.name, ex.swap_date)
        if not can_take(ex.requester, ex.swap_date):
            return '依頼者は %s にすでに勤務があります。' % ex.swap_date
        t2 = res_a.shift_type
        set_assignment(responder, ex.swap_date, None)
        set_assignment(ex.requester, ex.swap_date, t2, note='交換')
        _move_follow(responder, ex.requester, ex.swap_date, t2)
    set_assignment(ex.requester, ex.date, None)
    set_assignment(responder, ex.date, t1, note='交換' if ex.kind == 'swap' else '代行')
    _move_follow(ex.requester, responder, ex.date, t1)
    return None


def _move_follow(src, dst, d, t):
    """夜勤→明け のような翌日セットの勤務も一緒に移す"""
    if not t.next_type_id:
        return
    nd = d + datetime.timedelta(days=1)
    a = M.Assignment.get_or_none((M.Assignment.user == src) & (M.Assignment.date == nd))
    if a and a.shift_type_id == t.next_type_id:
        set_assignment(src, nd, None)
        if can_take(dst, nd):
            set_assignment(dst, nd, t.next_type)


def open_periods_for(user):
    q = M.Period.select().where(M.Period.status.in_(['open', 'closed', 'published'])).order_by(M.Period.start_date.desc())
    return [p for p in q if p.covers_user(user)]

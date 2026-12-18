# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""シフトの自動作成（たたき台）

貪欲法による高速な割り当てです。CGI でも数秒以内に終わるよう、最適化ソルバーは使いません。
- 休み希望の日には入れない
- 「この勤務を希望」は優先して入れる
- パート（employment=part）は「出勤できる／この勤務を希望」と出した日だけに入れる
- 常勤は休み希望以外の日に入れられる
- 連勤上限・夜勤回数上限・期間内の最大日数・最大時間を守る
- 夜勤のように翌日の勤務区分（明け）が決まっているものは自動でセットする
- 手入力したセル・承認済み休暇（locked）は上書きしない
"""
import datetime
import random
from collections import defaultdict

from . import models as M
from . import services as S

DEFAULT_MAX_CONSECUTIVE = 5


class _State(object):
    def __init__(self, user):
        self.user = user
        self.cells = {}         # date -> ShiftType
        self.days = 0
        self.nights = 0
        self.minutes = 0

    def put(self, d, t, start, end):
        self.cells[d] = t
        if start <= d <= end and t.kind == 'work':
            self.days += 1
            self.minutes += t.minutes()
            if t.is_night:
                self.nights += 1

    def is_work(self, d):
        t = self.cells.get(d)
        return t is not None and t.kind == 'work'

    def run_if(self, d):
        """d に勤務を入れた場合の連続勤務日数"""
        n = 1
        x = d - datetime.timedelta(days=1)
        while self.is_work(x):
            n += 1
            x -= datetime.timedelta(days=1)
        x = d + datetime.timedelta(days=1)
        while self.is_work(x):
            n += 1
            x += datetime.timedelta(days=1)
        return n


def _covers(req, t):
    """時間指定の出勤可が勤務時間を含むか"""
    if not (req.time_from and req.time_to and t.start_time and t.end_time):
        return True
    s, e = M._to_min(t.start_time), M._to_min(t.end_time)
    rf, rt = M._to_min(req.time_from), M._to_min(req.time_to)
    if e <= s:
        e += 1440
    if rt <= rf:
        rt += 1440
    return rf <= s and e <= rt


def generate(period, keep_existing=True, fill_off=True, seed=None, users=None, need_department=False):
    """自動作成を実行する。削除と書き込みは1つのトランザクションで行う（途中で失敗しても元に戻る）

    users を渡すと、その職員だけを対象にする（責任者が自部署の職員だけを作る場合など）。
    need_department に部署IDを渡すと、その部署の必要人数を使う（既定は募集期間の部署）。
    """
    with M.db.atomic():
        return _generate(period, keep_existing, fill_off, seed, users, need_department)


def _generate(period, keep_existing, fill_off, seed, users, need_department):
    rnd = random.Random(seed if seed is not None else period.id)
    if users is None:
        users = S.period_staff(period)
    dates = period.dates()
    start, end = dates[0], dates[-1]
    types = S.shift_types(['work'])
    off_types = [t for t in S.shift_types(['off'])]
    next_ids = set(t.next_type_id for t in types if t.next_type_id)
    default_off = next((t for t in off_types if t.id not in next_ids), off_types[0] if off_types else None)
    needs = S.needs_for(period.department_id if need_department is False else need_department, dates)

    reqs = S.requests_map(period, users)
    subs = dict((s.user_id, s) for s in M.Submission.select().where(M.Submission.period == period))

    look_from = start - datetime.timedelta(days=7)
    look_to = end + datetime.timedelta(days=7)
    existing = S.assignments_map(users, look_from, look_to)

    # 既存セルの削除（期間内・locked でないもの）
    del_q = M.Assignment.delete().where(
        (M.Assignment.user.in_([u.id for u in users])) &
        (M.Assignment.date >= start) & (M.Assignment.date <= end))
    if keep_existing:
        del_q = del_q.where(M.Assignment.locked == False)  # noqa: E712
    del_q.execute()

    states = {}
    for u in users:
        s = _State(u)
        for d, a in existing.get(u.id, {}).items():
            in_range = start <= d <= end
            if not in_range or (keep_existing and a.locked):
                s.put(d, a.shift_type, start, end)
        states[u.id] = s

    def target_of(u):
        sub = subs.get(u.id)
        t = sub.desired_days if sub and sub.desired_days else None
        if u.min_days and (t is None or t < u.min_days):
            t = u.min_days
        if u.max_days and t and t > u.max_days:
            t = u.max_days
        return t

    def available(u, d, t):
        s = states[u.id]
        if d in s.cells:
            return False
        allowed = u.allowed_type_ids()
        if allowed and t.id not in allowed:
            return False
        r = reqs.get(u.id, {}).get(d)
        if r is not None and r.kind == 'off':
            return False
        if u.employment == 'part' and (r is None or r.kind not in ('avail', 'shift')):
            return False
        if r is not None and r.kind == 'avail' and not _covers(r, t):
            return False
        if u.max_days and s.days >= u.max_days:
            return False
        if t.is_night and u.max_nights is not None and s.nights >= u.max_nights:
            return False
        if u.max_hours and (s.minutes + t.minutes()) > u.max_hours * 60:
            return False
        limit = u.max_consecutive or DEFAULT_MAX_CONSECUTIVE
        if s.run_if(d) > limit:
            return False
        if t.next_type_id:
            nd = d + datetime.timedelta(days=1)
            if nd in s.cells:
                return False
        return True

    def score(u, d, t):
        s = states[u.id]
        r = reqs.get(u.id, {}).get(d)
        sc = 0.0
        if r is not None:
            if r.kind == 'shift':
                sc += 100 if r.shift_type_id == t.id else -40
            elif r.kind == 'avail':
                sc += 30
        target = target_of(u)
        if target:
            sc += (target - s.days) * 6
        else:
            sc -= s.days * 3
        if t.is_night:
            sc -= s.nights * 10
        sc -= (s.run_if(d) - 1) * 4
        return sc + rnd.random()

    def assign(u, d, t):
        states[u.id].put(d, t, start, end)
        made.append((u, d, t))
        if t.next_type_id:
            nd = d + datetime.timedelta(days=1)
            if nd <= end and nd not in states[u.id].cells:
                states[u.id].put(nd, t.next_type, start, end)
                made.append((u, nd, t.next_type))

    made = []
    warnings = []
    shortages = {}
    # 夜勤など翌日に影響するものを先に、その後は必要人数の多い順
    order = sorted(types, key=lambda t: (0 if t.next_type_id or t.is_night else 1, t.sort))

    for d in dates:
        for t in order:
            need = needs.get((d, t.id), 0)
            have = sum(1 for s in states.values() if s.cells.get(d) is not None and s.cells[d].id == t.id)
            while have < need:
                cands = [u for u in users if available(u, d, t)]
                if not cands:
                    shortages.setdefault(d, []).append('%s−%d' % (t.name, need - have))
                    break
                best = max(cands, key=lambda u: score(u, d, t))
                assign(best, d, t)
                have += 1

    wd = '月火水木金土日'
    for d in sorted(shortages):
        warnings.append('%d/%d(%s) 不足 %s' % (d.month, d.day, wd[d.weekday()], '・'.join(shortages[d])))

    # 最低日数・希望日数に届かない人を、人手の薄い日に追加
    primary = types[0] if types else None
    if primary:
        coverage = defaultdict(int)
        for s in states.values():
            for d, t in s.cells.items():
                if t.kind == 'work':
                    coverage[d] += 1
        for u in users:
            target = target_of(u)
            if not target:
                continue
            s = states[u.id]
            for d in sorted(dates, key=lambda x: (coverage[x], rnd.random())):
                if s.days >= target:
                    break
                cand_types = [t for t in types if not t.is_night and not t.next_type_id]
                r = reqs.get(u.id, {}).get(d)
                if r is not None and r.kind == 'shift' and r.shift_type:
                    cand_types = [r.shift_type] + cand_types
                for t in cand_types:
                    if available(u, d, t):
                        assign(u, d, t)
                        coverage[d] += 1
                        break
            if s.days < (u.min_days or 0):
                warnings.append('%s さんは最低 %d 日に対して %d 日' % (u.name, u.min_days, s.days))

    if fill_off and default_off:
        for u in users:
            s = states[u.id]
            for d in dates:
                if d not in s.cells:
                    s.put(d, default_off, start, end)
                    made.append((u, d, default_off))

    rows = [{'user': u.id, 'date': d, 'shift_type': t.id, 'locked': False} for (u, d, t) in made]
    for i in range(0, len(rows), 200):
        M.Assignment.insert_many(rows[i:i + 200]).on_conflict_replace().execute()
    return {'count': len(made), 'warnings': warnings}

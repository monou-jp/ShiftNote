# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""公開デモ用のデータ作成と自動リセット

config.ini の [app] demo = true のとき、demo_reset_hours ごとにデータを作り直します。
cron が使えないレンタルサーバ（CGI）でも動くよう、リクエスト時に経過時間を見てリセットします。
"""
import datetime
import os
import random

from .config import config
from . import models as M
from . import security as sec
from . import settings as st

DEMO_PASSWORD = 'demo1234'

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None


def maybe_reset():
    last = st.get('demo_last_reset')
    hours = config.getint('app', 'demo_reset_hours')
    need = not st.get('setup_done')
    if not need and last:
        try:
            ts = datetime.datetime.strptime(last, '%Y-%m-%d %H:%M:%S')
            need = (M.now() - ts).total_seconds() > hours * 3600
        except ValueError:
            need = True
    elif not last:
        need = True
    if need:
        reset()


def reset(seed=None):
    lock_path = os.path.join(config.data_dir, 'demo.lock')
    os.makedirs(config.data_dir, exist_ok=True)
    lf = open(lock_path, 'w')
    try:
        if fcntl:
            try:
                fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return  # 別のプロセスがリセット中
        database = M.db.obj
        with database.atomic():
            for model in reversed(M.ALL_MODELS):
                if model is not M.Setting:
                    model.delete().execute()
            M.Setting.delete().where(M.Setting.key != 'schema_version').execute()
        for t in M.ALL_MODELS:
            try:
                database.execute_sql("DELETE FROM sqlite_sequence WHERE name = ?", (t._meta.table_name,))
            except Exception:
                pass
        st.load()
        with database.atomic():
            seed_demo(seed)
        st.set_many({'demo_last_reset': M.now().strftime('%Y-%m-%d %H:%M:%S')})
    finally:
        if fcntl:
            try:
                fcntl.flock(lf, fcntl.LOCK_UN)
            except OSError:
                pass
        lf.close()


FAMILY = ['佐藤', '鈴木', '高橋', '田中', '伊藤', '渡辺', '山本', '中村', '小林', '加藤', '吉田', '山田',
          '佐々木', '山口', '松本', '井上', '木村', '林', '清水', '森', '池田', '橋本']
GIVEN = ['美咲', '陽子', '恵', '裕子', '真由美', '彩', '直美', '優', '翔太', '大輔', '香織', '由美',
         '舞', '健', '千尋', '沙織', '智子', '亮', '明美', '拓也', '麻衣', '聡']
KANA_F = ['さとう', 'すずき', 'たかはし', 'たなか', 'いとう', 'わたなべ', 'やまもと', 'なかむら', 'こばやし',
          'かとう', 'よしだ', 'やまだ', 'ささき', 'やまぐち', 'まつもと', 'いのうえ', 'きむら', 'はやし',
          'しみず', 'もり', 'いけだ', 'はしもと']


def seed_demo(seed=None):
    from .presets import apply_preset
    from . import services as S
    from . import scheduler
    rnd = random.Random(seed if seed is not None else 42)
    depts = apply_preset('hospital')
    # デモ用に日勤の必要人数を控えめにする
    nikkin = M.ShiftType.get(M.ShiftType.code == '日')
    M.Need.update(count=4).where((M.Need.shift_type == nikkin) & (M.Need.weekday < 5)).execute()
    M.Need.update(count=3).where((M.Need.shift_type == nikkin) & (M.Need.weekday >= 5)).execute()
    for d in depts[1:]:
        M.Need.update(count=1).where((M.Need.department == d) & (M.Need.shift_type != nikkin)).execute()
    st.set_many({'facility_name': 'デモ記念病院', 'setup_done': '1'})
    roles = list(M.JobRole.select().order_by(M.JobRole.sort))
    pw = sec.hash_password(DEMO_PASSWORD)

    admin = M.User.create(login_id='admin', name='管理 太郎', kana='かんり たろう', role='admin',
                          password_hash=pw, login_token=sec.new_token(), department=None, sort=0)
    manager = M.User.create(login_id='manager', name='看護 師長', kana='かんご しちょう', role='manager',
                            password_hash=pw, login_token=sec.new_token(), department=depts[0],
                            job_role=roles[0], sort=1, max_nights=0, min_days=18)
    staff = []
    idx = 0
    for di, dept in enumerate(depts):
        n = 17 if di == 0 else 10
        for i in range(n):
            fam, given, kana = FAMILY[idx % len(FAMILY)], GIVEN[(idx * 7 + idx // len(GIVEN)) % len(GIVEN)], KANA_F[idx % len(KANA_F)]
            part = (i >= n - 2)
            role = roles[0] if i < n - 4 else (roles[1] if i < n - 2 else roles[2])
            u = M.User.create(
                login_id='s%03d' % (idx + 1), name='%s %s' % (fam, given), kana=kana, department=dept,
                job_role=role, employment='part' if part else 'full', password_hash=pw,
                login_token=sec.new_token(), sort=10 + i,
                min_days=None if part else 19, max_days=12 if part else 22,
                max_nights=0 if part else 8, max_consecutive=5)
            staff.append(u)
            idx += 1
    demo_staff = staff[0]
    demo_staff.login_id = 'staff'
    demo_staff.save()

    today = datetime.date.today()
    this_start, this_end = S.month_bounds(today.year, today.month)
    nm = this_end + datetime.timedelta(days=1)
    next_start, next_end = S.month_bounds(nm.year, nm.month)

    types = dict((t.code, t) for t in M.ShiftType.select())
    leave = types['年']
    for u in [manager] + staff:
        if u.employment == 'full':
            M.LeaveGrant.create(user=u, leave_type=leave, days=rnd.choice([10, 12, 14, 16, 20]),
                                granted_on=today.replace(month=4, day=1) if today.month >= 4 else today.replace(year=today.year - 1, month=4, day=1))

    # 今月：公開済み
    for dept in depts:
        p = M.Period.create(title='%d年%d月' % (this_start.year, this_start.month), start_date=this_start,
                            end_date=this_end, department=dept, status='published', max_off=3,
                            deadline=datetime.datetime.combine(this_start - datetime.timedelta(days=10), datetime.time(23, 59)),
                            published_at=datetime.datetime.combine(this_start - datetime.timedelta(days=5), datetime.time(9, 0)))
        _random_requests(rnd, p, S.staff_of(dept.id), types, submit_rate=1.0)
        scheduler.generate(p, keep_existing=True, fill_off=True, seed=7)

    # 来月：受付中
    deadline = datetime.datetime.combine(min(today + datetime.timedelta(days=9), next_start - datetime.timedelta(days=3)),
                                         datetime.time(23, 59))
    if deadline < M.now():
        deadline = M.now() + datetime.timedelta(days=5)
    for dept in depts:
        p = M.Period.create(title='%d年%d月' % (next_start.year, next_start.month), start_date=next_start,
                            end_date=next_end, department=dept, status='open', max_off=3, deadline=deadline,
                            message='希望休は3日までです。研修・通院など動かせない予定は「必ず休み」で出してください。')
        members = [u for u in S.staff_of(dept.id) if u.login_id != 'staff']
        _random_requests(rnd, p, members, types, submit_rate=0.7)

    # 休暇申請・交換
    lr_day = today + datetime.timedelta(days=12)
    M.LeaveRequest.create(user=staff[2], leave_type=leave, start_date=lr_day, end_date=lr_day, days=1,
                          reason='子どもの学校行事のため')
    M.LeaveRequest.create(user=staff[4], leave_type=leave, start_date=lr_day + datetime.timedelta(days=3),
                          end_date=lr_day + datetime.timedelta(days=3), part='pm', days=0.5, reason='通院')
    cells = S.assignments_map([staff[3], staff[5]], today + datetime.timedelta(days=2), this_end)
    a3 = [(d, a) for d, a in sorted(cells.get(staff[3].id, {}).items()) if a.shift_type.kind == 'work']
    for d, a in a3:
        if S.can_take(staff[5], d):
            M.Exchange.create(requester=staff[3], date=d, kind='cover', responder=staff[5], status='accepted',
                              message='家族の用事のため、どなたか代わっていただけると助かります。',
                              responded_at=M.now())
            break
    for d, a in a3[3:]:
        M.Exchange.create(requester=staff[3], date=d, kind='cover', status='open',
                          message='この日の勤務を代わってくださる方を探しています。')
        break

    M.Notification.create(user=demo_staff, message='「%d年%d月」のシフト希望の受付が始まりました' % (next_start.year, next_start.month),
                          link='/requests/%d' % M.Period.select().where(M.Period.status == 'open').first().id)
    M.Notification.create(user=demo_staff, message='「%d年%d月」のシフトが公開されました' % (this_start.year, this_start.month),
                          link='/shifts', is_read=True)
    M.AuditLog.create(user=admin, action='demo_reset', detail='デモデータを作成しました')


def _random_requests(rnd, period, users, types, submit_rate):
    dates = period.dates()
    work_types = [types['日'], types['夜'], types['早'], types['遅']]
    for u in users:
        if rnd.random() > submit_rate:
            continue
        rows = []
        chosen = set()
        n_off = rnd.randint(1, 3)
        for d in rnd.sample(dates, n_off):
            chosen.add(d)
            rows.append(dict(period=period, user=u, date=d, kind='off', strong=rnd.random() < 0.3))
        if u.employment == 'part':
            for d in dates:
                if d not in chosen and d.weekday() < 5 and rnd.random() < 0.55:
                    rows.append(dict(period=period, user=u, date=d, kind='avail', time_from='08:30', time_to='17:00'))
        else:
            for d in rnd.sample([x for x in dates if x not in chosen], rnd.randint(0, 3)):
                rows.append(dict(period=period, user=u, date=d, kind='shift', shift_type=rnd.choice(work_types)))
        if rows:
            M.Request.insert_many(rows).execute()
        M.Submission.create(period=period, user=u, submitted_at=M.now() - datetime.timedelta(hours=rnd.randint(2, 200)),
                            desired_days=None, comment='')

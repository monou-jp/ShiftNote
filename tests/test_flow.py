# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""デモデータを使った一通りの操作テスト"""
import datetime
import json

from conftest import csrf_of, demo_login


def test_login_page_and_demo(client):
    r = client.get('/login')
    assert 'デモモード' in r.text
    assert 'demo1234' in r.text


def test_password_login_and_lockout(client):
    r = client.get('/login')
    tok = csrf_of(r)
    r = client.post('/login', {'_csrf': tok, 'login_id': 'staff', 'password': 'demo1234'})
    assert r.status_int == 302
    c2 = client.__class__(client.app, extra_environ={'REMOTE_ADDR': '10.0.0.9'})
    r = c2.get('/login')
    tok = csrf_of(r)
    for _ in range(9):
        r = c2.post('/login', {'_csrf': tok, 'login_id': 's005', 'password': 'wrong'})
    assert 'しばらくログインできません' in r.text


def test_csrf_required(client):
    demo_login(client, 'staff')
    r = client.post('/leaves', {'leave_type': '1'}, expect_errors=True)
    assert r.status_int == 400


def test_staff_pages(client):
    demo_login(client, 'staff')
    for path in ['/', '/requests', '/shifts', '/shifts/team', '/leaves', '/exchanges', '/notifications', '/account']:
        r = client.get(path)
        assert r.status_int == 200, path
    r = client.get('/admin', expect_errors=True)
    assert r.status_int == 403


def test_submit_requests(client):
    from app import models as M
    demo_login(client, 'staff')
    p = M.Period.select().where(M.Period.status == 'open').first()
    user = M.User.get(M.User.login_id == 'staff')
    if not p.covers_user(user):
        p = M.Period.select().where((M.Period.status == 'open') & (M.Period.department == user.department)).first()
    r = client.get('/requests/%d' % p.id)
    assert 'ペン' in r.text
    d = [x.isoformat() for x in p.dates()]
    t = M.ShiftType.get(M.ShiftType.code == '日')
    payload = {d[0]: {'k': 'off'}, d[1]: {'k': 'off', 's': True}, d[2]: {'k': 'avail', 'f': '09:00', 'to': '15:00'},
               d[3]: {'k': 'shift', 't': t.id}, '1999-01-01': {'k': 'off'}}
    r = client.post('/requests/%d' % p.id, {'_csrf': csrf_of(r), 'payload': json.dumps(payload), 'action': 'submit',
                                            'desired_days': '20', 'comment': '夜勤は月4回まで'})
    r = r.follow()
    assert '提出しました' in r.text
    reqs = list(M.Request.select().where((M.Request.period == p) & (M.Request.user == user)))
    assert len(reqs) == 4
    sub = M.Submission.get((M.Submission.period == p) & (M.Submission.user == user))
    assert sub.submitted_at and sub.desired_days == 20 and sub.comment == '夜勤は月4回まで'
    # 上限超え
    payload = dict((x, {'k': 'off'}) for x in d[:5])
    r = client.get('/requests/%d' % p.id)
    r = client.post('/requests/%d' % p.id, {'_csrf': csrf_of(r), 'payload': json.dumps(payload), 'action': 'submit'})
    assert '3 日まで' in r.text
    # 前回パターン
    r = client.get('/requests/%d/previous.json' % p.id)
    assert r.status_int == 200


def test_manager_board_auto_publish(client):
    from app import models as M
    demo_login(client, 'manager')
    for path in ['/admin', '/admin/periods', '/admin/staff', '/admin/leaves', '/admin/exchanges', '/admin/needs',
                 '/admin/closed-days', '/admin/staff/import', '/admin/staff/links', '/admin/staff/new']:
        assert client.get(path).status_int == 200, path
    # 責任者は施設設定に入れない
    assert client.get('/admin/settings', expect_errors=True).status_int == 403
    mgr = M.User.get(M.User.login_id == 'manager')
    p = M.Period.select().where((M.Period.status == 'open') & (M.Period.department == mgr.department)).first()
    r = client.get('/admin/periods/%d' % p.id)
    assert '提出状況' in r.text
    r = client.get('/admin/periods/%d/board' % p.id)
    assert 'window.BOARD' in r.text
    tok = csrf_of(r)
    r = client.post('/admin/periods/%d/auto' % p.id, {'_csrf': tok, 'keep': '1', 'fill_off': '1'}).follow()
    n = M.Assignment.select().where((M.Assignment.date >= p.start_date) & (M.Assignment.date <= p.end_date)).count()
    assert n > 100
    # 休み希望の日には勤務が入っていない
    for rq in M.Request.select().where((M.Request.period == p) & (M.Request.kind == 'off')):
        a = M.Assignment.get_or_none((M.Assignment.user == rq.user) & (M.Assignment.date == rq.date))
        assert a is None or a.shift_type.kind != 'work', (rq.user.name, rq.date)
    # 夜勤の翌日は明け
    night = M.ShiftType.get(M.ShiftType.code == '夜')
    for a in M.Assignment.select().where((M.Assignment.shift_type == night) & (M.Assignment.date < p.end_date) & (M.Assignment.date >= p.start_date)):
        nxt = M.Assignment.get_or_none((M.Assignment.user == a.user) & (M.Assignment.date == a.date + datetime.timedelta(days=1)))
        assert nxt and nxt.shift_type.code == '明'
    # 連勤上限
    from app import services as S
    users = S.period_staff(p)
    amap = S.assignments_map(users, p.start_date, p.end_date)
    for u in users:
        assert S.max_consecutive(amap.get(u.id, {}), p.start_date, p.end_date) <= (u.max_consecutive or 5)
    r = client.get('/admin/periods/%d/warnings' % p.id)
    assert 'w' in r.json
    # 保存（JSON）
    staff = M.User.get(M.User.login_id == 'staff')
    day = M.ShiftType.get(M.ShiftType.code == '日')
    body = {'changes': [{'u': staff.id, 'd': p.start_date.isoformat(), 't': day.id},
                        {'u': staff.id, 'd': (p.start_date + datetime.timedelta(days=1)).isoformat(), 't': None}],
            'needs': [{'d': p.start_date.isoformat(), 't': day.id, 'c': 9}]}
    r = client.post_json('/admin/periods/%d/board/save' % p.id, body, headers={'X-CSRF-Token': tok})
    assert r.json['saved'] == 2
    a = M.Assignment.get((M.Assignment.user == staff) & (M.Assignment.date == p.start_date))
    assert a.locked and a.shift_type_id == day.id
    assert M.DateNeed.select().where(M.DateNeed.date == p.start_date).first().count == 9
    # 印刷・CSV
    assert '勤務表' in client.get('/admin/periods/%d/print?req=1' % p.id).text
    csv = client.get('/admin/periods/%d/csv' % p.id)
    assert csv.body.startswith(b'\xef\xbb\xbf') and staff.name.encode() in csv.body
    # 公開
    r = client.post('/admin/periods/%d/status' % p.id, {'_csrf': tok, 'status': 'published'}).follow()
    assert M.Period.get_by_id(p.id).status == 'published'
    assert M.Notification.select().where((M.Notification.user == staff) & (M.Notification.message.contains('公開'))).exists()


def test_staff_sees_published_and_ical(client):
    from app import models as M
    from app.views_auth import ical_token
    demo_login(client, 'staff')
    staff = M.User.get(M.User.login_id == 'staff')
    r = client.get('/shifts')
    assert '出勤日' in r.text
    r = client.get('/ical/%d/%s.ics' % (staff.id, ical_token(staff)))
    assert r.content_type == 'text/calendar' and 'BEGIN:VEVENT' in r.text
    assert client.get('/ical/%d/bad.ics' % staff.id, expect_errors=True).status_int == 404


def test_leave_flow(client):
    from app import models as M
    demo_login(client, 'staff')
    staff = M.User.get(M.User.login_id == 'staff')
    lt = M.ShiftType.get(M.ShiftType.code == '年')
    d = datetime.date.today() + datetime.timedelta(days=20)
    r = client.get('/leaves')
    r = client.post('/leaves', {'_csrf': csrf_of(r), 'leave_type': lt.id, 'start_date': d.isoformat(), 'part': 'full', 'reason': '旅行'}).follow()
    assert '申請しました' in r.text
    lr = M.LeaveRequest.select().where(M.LeaveRequest.user == staff).order_by(M.LeaveRequest.id.desc()).first()
    demo_login(client, 'manager')
    r = client.get('/admin/leaves')
    r = client.post('/admin/leaves/%d/decide' % lr.id, {'_csrf': csrf_of(r), 'decision': 'approve'}).follow()
    a = M.Assignment.get((M.Assignment.user == staff) & (M.Assignment.date == d))
    assert a.shift_type_id == lt.id and a.locked
    bal = __import__('app.services', fromlist=['x']).leave_balance(staff, lt)
    assert bal['used'] >= 1


def test_exchange_flow(client):
    from app import models as M
    from app import services as S
    ex = M.Exchange.select().where(M.Exchange.status == 'accepted').first()
    assert ex is not None
    demo_login(client, 'manager')
    r = client.get('/admin/exchanges')
    assert ex.requester.name in r.text
    before = M.Assignment.get((M.Assignment.user == ex.requester) & (M.Assignment.date == ex.date)).shift_type_id
    r = client.post('/admin/exchanges/%d/decide' % ex.id, {'_csrf': csrf_of(r), 'decision': 'approve'}).follow()
    assert M.Exchange.get_by_id(ex.id).status == 'done'
    got = M.Assignment.get((M.Assignment.user == ex.responder) & (M.Assignment.date == ex.date))
    assert got.shift_type_id == before
    assert S.can_take(ex.requester, ex.date)


def test_admin_pages_and_masters(client):
    from app import models as M
    demo_login(client, 'admin')
    for path in ['/admin/settings', '/admin/audit', '/admin/shift-types', '/admin/departments', '/admin/job-roles']:
        assert client.get(path).status_int == 200, path
    r = client.get('/admin/shift-types')
    r = client.post('/admin/shift-types', {'_csrf': csrf_of(r), 'code': '研', 'name': '研修', 'kind': 'work',
                                           'start_time': '09:00', 'end_time': '17:00', 'break_minutes': '60',
                                           'color': '#336699', 'requestable': '1'}).follow()
    assert M.ShiftType.select().where(M.ShiftType.name == '研修').exists()
    # デモではバックアップ不可
    assert client.get('/admin/backup', expect_errors=True).status_int == 403
    # CSV 取り込み（Shift_JIS）
    r = client.get('/admin/staff/import')
    csv = '職員ID,氏名,ふりがな,メール,部署,職種,雇用形態,権限\nX01,新人 一郎,しんじん,,新しい病棟,看護師,パート,職員\n'.encode('cp932')
    r = client.post('/admin/staff/import', {'_csrf': csrf_of(r)}, upload_files=[('file', 'staff.csv', csv)])
    assert '追加 1 人' in r.text
    u = M.User.get(M.User.login_id == 'X01')
    assert u.department.name == '新しい病棟' and u.employment == 'part'
    # 個人URLでログイン → 管理画面は不可
    c = client.__class__(client.app, extra_environ={'REMOTE_ADDR': '127.0.0.2'})
    r = c.get('/k/%s' % u.login_token).follow()
    assert '新人 一郎' in r.text
    admin = M.User.get(M.User.login_id == 'admin')
    c2 = client.__class__(client.app, extra_environ={'REMOTE_ADDR': '127.0.0.3'})
    c2.get('/k/%s' % admin.login_token)
    assert c2.get('/admin', expect_errors=True).status_int == 403
    assert c.get('/k/invalid-token', expect_errors=True).status_int == 404


def test_cgi_style_urls(wsgi):
    """CGI（/dir/index.cgi/...）配下でもリンクと静的ファイルのパスが正しいこと"""
    from webtest import TestApp
    c = TestApp(wsgi, extra_environ={'SCRIPT_NAME': '/kibou/index.cgi', 'REMOTE_ADDR': '127.0.0.9'})
    r = c.get('/login')
    assert 'action="/kibou/index.cgi/login"' in r.text
    assert 'href="/kibou/static/css/app.css' in r.text
    assert 'Path=/kibou/' in r.headers.get('Set-Cookie', '')


def test_holidays():
    from app.holidays import holiday_name
    assert holiday_name(datetime.date(2026, 1, 12)) == '成人の日'
    assert holiday_name(datetime.date(2026, 5, 6)) == '振替休日'
    assert holiday_name(datetime.date(2026, 9, 22)) == '国民の休日'
    assert holiday_name(datetime.date(2026, 9, 23)) == '秋分の日'
    assert holiday_name(datetime.date(2027, 3, 21)) == '春分の日'


def test_security_helpers():
    from app import security as sec
    h = sec.hash_password('パスワード123')
    assert sec.verify_password('パスワード123', h)
    assert not sec.verify_password('x', h)
    s = sec.sign('k', {'a': 1})
    assert sec.unsign('k', s) == {'a': 1}
    assert sec.unsign('other', s) is None
    assert sec.unsign('k', s[:-1] + ('0' if s[-1] != '0' else '1')) is None

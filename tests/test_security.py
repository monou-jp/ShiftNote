# SPDX-License-Identifier: AGPL-3.0-or-later
"""権限・入力検証まわりの回帰テスト"""
import datetime
import json

from conftest import csrf_of, demo_login


def _admin_in_managers_dept():
    """責任者と同じ部署にいる管理者を用意する"""
    from app import models as M
    from app import security as sec
    mgr = M.User.get(M.User.login_id == 'manager')
    u = M.User.get_or_none(M.User.login_id == 'admin2')
    if not u:
        u = M.User.create(login_id='admin2', name='第二 管理者', role='admin', department=mgr.department,
                          password_hash=sec.hash_password('original-pass'), login_token=sec.new_token())
    return mgr, u


def test_manager_cannot_edit_admin_or_other_manager(client):
    from app import models as M
    from app import security as sec
    mgr, adm = _admin_in_managers_dept()
    peer = M.User.get_or_none(M.User.login_id == 'manager2')
    if not peer:
        peer = M.User.create(login_id='manager2', name='別の 責任者', role='manager', department=mgr.department,
                             password_hash=sec.hash_password('original-pass'), login_token=sec.new_token())
    demo_login(client, 'manager')
    r = client.get('/admin/staff')
    tok = csrf_of(r)
    for target in (adm, peer):
        assert client.get('/admin/staff/%d' % target.id, expect_errors=True).status_int == 404
        r = client.post('/admin/staff/%d' % target.id, {'_csrf': tok, 'login_id': target.login_id, 'name': 'x',
                                                        'role': 'staff', 'active': '1'}, expect_errors=True)
        assert r.status_int == 404
        r = client.post('/admin/staff/%d/token' % target.id, {'_csrf': tok}, expect_errors=True)
        assert r.status_int == 404
    # CSV 取り込みでも上書きできない
    r = client.get('/admin/staff/import')
    csv = ('職員ID,氏名,ふりがな,メール,部署,職種,雇用形態,権限,最低日数,最大日数,連勤上限,夜勤上限,最大時間,パスワード\n'
           'admin2,乗っ取り,,,,,,職員,,,,,,hacked-pass\n').encode('utf-8')
    r = client.post('/admin/staff/import', {'_csrf': csrf_of(r)}, upload_files=[('file', 's.csv', csv)])
    assert '別の部署の職員です' in r.text or 'できません' in r.text
    adm = M.User.get_by_id(adm.id)
    assert adm.role == 'admin' and adm.name == '第二 管理者'
    assert sec.verify_password('original-pass', adm.password_hash)


def test_manager_cannot_approve_own_leave(client):
    from app import models as M
    mgr = M.User.get(M.User.login_id == 'manager')
    lt = M.ShiftType.get(M.ShiftType.code == '年')
    d = datetime.date.today() + datetime.timedelta(days=40)
    lr = M.LeaveRequest.create(user=mgr, leave_type=lt, start_date=d, end_date=d, days=1)
    demo_login(client, 'manager')
    r = client.get('/admin/leaves')
    client.post('/admin/leaves/%d/decide' % lr.id, {'_csrf': csrf_of(r), 'decision': 'approve'})
    assert M.LeaveRequest.get_by_id(lr.id).status == 'pending'


def test_open_redirect_blocked(client):
    from app.web import safe_path
    assert safe_path('/shifts') == '/shifts'
    for bad in ('//evil.example', '/\\evil.example', 'https://evil.example', 'javascript:alert(1)', '/a\r\nb', None):
        assert safe_path(bad) is None
    r = client.get('/login')
    r = client.post('/login', {'_csrf': csrf_of(r), 'login_id': 'staff', 'password': 'demo1234',
                               'next': '/\\evil.example'})
    assert r.status_int == 302 and 'evil' not in r.location


def test_script_json_cannot_break_out():
    from app.web import script_json
    s = str(script_json({'x': '</script><script>alert(1)</script><!--'}))
    assert '<' not in s and '>' not in s
    assert json.loads(s)['x'].startswith('</script>')


def test_request_payload_garbage_does_not_crash(client):
    from app import models as M
    demo_login(client, 'staff')
    user = M.User.get(M.User.login_id == 'staff')
    p = M.Period.create(title='入力テスト', start_date=datetime.date(2032, 1, 1), end_date=datetime.date(2032, 1, 31),
                        department=user.department, status='open')
    r = client.get('/requests/%d' % p.id)
    for payload in ('[1,2,3]', '"str"', '{"2000-01-01": 5}', 'not json'):
        r2 = client.post('/requests/%d' % p.id, {'_csrf': csrf_of(r), 'payload': payload, 'action': 'draft'})
        assert r2.status_int in (200, 302)


def test_board_save_rejects_bad_counts(client):
    from app import models as M
    demo_login(client, 'manager')
    mgr = M.User.get(M.User.login_id == 'manager')
    p = M.Period.select().where(M.Period.department == mgr.department).first()
    r = client.get('/admin/periods/%d/board' % p.id)
    day = M.ShiftType.get(M.ShiftType.code == '日')
    body = {'changes': ['x', {'u': 'a'}], 'needs': [{'d': p.start_date.isoformat(), 't': day.id, 'c': 'abc'}, 5]}
    r = client.post_json('/admin/periods/%d/board/save' % p.id, body, headers={'X-CSRF-Token': csrf_of(r)})
    assert r.json['ok']


def test_manager_auto_on_global_period_keeps_other_departments(client):
    """全部署向けの募集で責任者が自動作成しても、他部署のシフトは消えない"""
    from app import models as M
    mgr = M.User.get(M.User.login_id == 'manager')
    p = M.Period.create(title='全体テスト', start_date=datetime.date(2031, 1, 1), end_date=datetime.date(2031, 1, 31),
                        department=None, status='closed')
    other = M.User.select().where((M.User.department != mgr.department) & (M.User.role == 'staff')).first()
    off = M.ShiftType.get(M.ShiftType.code == '休')
    M.Assignment.create(user=other, date=datetime.date(2031, 1, 5), shift_type=off, locked=False)
    demo_login(client, 'manager')
    r = client.get('/admin/periods/%d/board' % p.id)
    client.post('/admin/periods/%d/auto' % p.id, {'_csrf': csrf_of(r), 'keep': '1', 'fill_off': '1'})
    a = M.Assignment.get_or_none((M.Assignment.user == other) & (M.Assignment.date == datetime.date(2031, 1, 5)))
    assert a is not None and a.shift_type_id == off.id
    n_other = M.Assignment.select().where((M.Assignment.user == other) &
                                          (M.Assignment.date >= p.start_date) & (M.Assignment.date <= p.end_date)).count()
    assert n_other == 1
    # 全部署向けの期間そのものは責任者には変えられない
    r = client.post('/admin/periods/%d/status' % p.id, {'_csrf': csrf_of(r), 'status': 'published'}, expect_errors=True)
    assert r.status_int == 403
    assert M.Period.get_by_id(p.id).status == 'closed'


def test_invalid_email_rejected(client):
    from app import models as M
    demo_login(client, 'staff')
    r = client.get('/account')
    r = client.post('/account', {'_csrf': csrf_of(r), 'action': 'email', 'email': 'a@b.jp\r\nBcc: x@y.jp'})
    assert '形式が正しくありません' in r.text
    assert '\n' not in M.User.get(M.User.login_id == 'staff').email


def test_security_headers_and_source_link(client):
    r = client.get('/login')
    assert "frame-ancestors 'self'" in r.headers['Content-Security-Policy']
    assert r.headers['X-Content-Type-Options'] == 'nosniff'
    assert 'github.com/monou-jp/ShiftNote' in r.text   # AGPL 第13条のソース提供リンク


def test_csv_formula_injection_escaped(client):
    from app import models as M
    staff = M.User.get(M.User.login_id == 's002')
    staff.name = '=HYPERLINK("http://evil")'
    staff.save()
    demo_login(client, 'admin')
    body = client.get('/admin/staff/export').body.decode('utf-8-sig')
    assert "'=HYPERLINK" in body


def test_ical_folding_and_timezone():
    from app.views_auth import _ics_fold
    long = 'SUMMARY:' + 'あ' * 60
    folded = _ics_fold(long)
    assert all(len(x.encode('utf-8')) <= 75 for x in folded.split('\r\n'))
    assert folded.replace('\r\n ', '') == long


def test_healthz(client):
    r = client.get('/healthz')
    assert r.text.strip() == 'ok'

# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""デモでない新規インストールの初期設定（別プロセスで実行）"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r'''
import re, sys
sys.path.insert(0, ROOT)
from webtest import TestApp
from app import create_app
c = TestApp(create_app(), extra_environ={'REMOTE_ADDR': '127.0.0.1'})
tok = lambda r: re.search(r'name="_csrf" value="([0-9a-f]+)"', r.text).group(1)
r = c.get('/')
assert r.status_int == 302 and r.location.endswith('/setup'), r.location
r = c.get('/setup')
assert '業種' in r.text
r = c.post('/setup', {'_csrf': tok(r), 'facility_name': 'カフェ テスト', 'preset': 'restaurant', 'login_id': 'owner',
                      'name': '店長', 'password': 'short', 'password2': 'short'})
assert '8文字以上' in r.text
r = c.post('/setup', {'_csrf': tok(r), 'facility_name': 'カフェ テスト', 'preset': 'restaurant', 'login_id': 'owner',
                      'name': '店長', 'password': 'password123', 'password2': 'password123'}).follow()
assert 'ダッシュボード' in r.text, r.text[:300]
from app import models as M
assert M.ShiftType.select().where(M.ShiftType.name == 'ランチ').exists()
# 職員追加 → 募集作成 → 自動作成
r = c.get('/admin/staff/new')
for i in range(6):
    r = c.get('/admin/staff/new')
    c.post('/admin/staff/new', {'_csrf': tok(r), 'login_id': 'p%d' % i, 'name': 'バイト%d' % i, 'employment': 'part',
                                'department': str(M.Department.select().first().id), 'role': 'staff', 'max_hours': '80'})
assert M.User.select().count() == 7
r = c.get('/admin/periods/new')
assert '新しい募集' in r.text
r = c.post('/admin/periods/new', {'_csrf': tok(r), 'start_date': '2026-11-01', 'end_date': '2026-11-15',
                                  'deadline': '2026-10-25T23:59', 'department': '', 'max_off': '0', 'open_now': '1'})
p = M.Period.select().first()
assert p.status == 'open' and len(p.dates()) == 15
# バイトが「出勤できる」を出す
import json
for u in M.User.select().where(M.User.login_id.startswith('p')):
    for d in p.dates():
        if (d.day + u.id) % 3:
            M.Request.create(period=p, user=u, date=d, kind='avail', time_from='10:00', time_to='23:00')
r = c.get('/admin/periods/%d/board' % p.id)
c.post('/admin/periods/%d/auto' % p.id, {'_csrf': tok(r), 'keep': '1'})
n = M.Assignment.select().count()
assert n > 20, n
# パートは出勤できる日だけに入っている
for a in M.Assignment.select():
    if a.shift_type.kind == 'work' and a.user.employment == 'part':
        assert M.Request.select().where((M.Request.user == a.user) & (M.Request.date == a.date)).exists()
# バックアップ
r = c.get('/admin/backup')
assert r.body[:15] == b'SQLite format 3'
print('SETUP_OK', n)
'''


def test_fresh_install_setup():
    tmp = tempfile.mkdtemp(prefix='kibou-setup-')
    env = dict(os.environ, SHIFTNOTE_APP_DATA_DIR=tmp, SHIFTNOTE_APP_DEMO='false', SHIFTNOTE_APP_DEBUG='true')
    out = subprocess.run([sys.executable, '-c', 'ROOT=%r\n' % ROOT + SCRIPT], env=env, capture_output=True, text=True)
    assert 'SETUP_OK' in out.stdout, out.stdout + out.stderr

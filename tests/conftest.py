# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# テストごとに専用のデータディレクトリを使う（本番データに触れない）
_tmp = tempfile.mkdtemp(prefix='kibou-test-')
os.environ.setdefault('SHIFTNOTE_APP_DATA_DIR', _tmp)
os.environ.setdefault('SHIFTNOTE_APP_DEMO', 'true')
os.environ.setdefault('SHIFTNOTE_APP_DEBUG', 'true')

import pytest  # noqa: E402
from webtest import TestApp  # noqa: E402


@pytest.fixture(scope='session')
def wsgi():
    from app import create_app
    return create_app()


@pytest.fixture()
def client(wsgi):
    return TestApp(wsgi, extra_environ={'REMOTE_ADDR': '127.0.0.1'})


def csrf_of(resp):
    m = re.search(r'name="_csrf" value="([0-9a-f]+)"', resp.text)
    return m.group(1) if m else None


def demo_login(client, login_id):
    from app import models as M
    client.reset()
    r = client.get('/login')
    uid = M.User.get(M.User.login_id == login_id).id
    r = client.post('/demo/login/%d' % uid, {'_csrf': csrf_of(r)})
    return r.follow()

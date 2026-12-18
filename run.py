# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""開発用・小規模用サーバ

  python run.py                      → http://127.0.0.1:8080/
  python run.py --host 0.0.0.0       → 院内LANから接続（waitress が入っていれば自動で使用）
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
sys.path.insert(0, HERE)

import bottle  # noqa: E402
from app import create_app  # noqa: E402

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--server', default='auto', help='auto / waitress / wsgiref')
    ap.add_argument('--reload', action='store_true')
    a = ap.parse_args()
    server = a.server
    if server == 'auto':
        try:
            import waitress  # noqa: F401
            server = 'waitress'
        except ImportError:
            server = 'wsgiref'
    print('ShiftNote: http://%s:%d/  (server=%s)' % (a.host, a.port, server))
    bottle.run(create_app(), host=a.host, port=a.port, server=server, reloader=a.reload, quiet=False)

# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""WSGI 入口（院内サーバ用）

  waitress（Windows/Linux）:  waitress-serve --listen=0.0.0.0:8080 wsgi:application
  gunicorn（Linux）:          gunicorn -w 2 -b 0.0.0.0:8080 wsgi:application
  Apache mod_wsgi:            WSGIScriptAlias /shiftnote /path/to/shiftnote/wsgi.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
sys.path.insert(0, HERE)

from app import create_app  # noqa: E402

application = create_app()

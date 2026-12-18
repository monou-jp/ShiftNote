#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""CGI 入口（レンタルサーバ・既存 Apache 用）

1行目の python3 のパスはサーバに合わせて書き換えてください。
  例) Xserver:  #!/usr/bin/python3.11   ロリポップ: #!/usr/local/bin/python3
パーミッションは 755（または 705）にします。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))   # pip install -t lib で同梱したライブラリ
sys.path.insert(0, HERE)

import bottle  # noqa: E402
from app import create_app  # noqa: E402

bottle.run(create_app(), server='cgi', quiet=True)

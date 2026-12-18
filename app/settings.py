# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""施設ごとの設定（DB の Setting テーブル。管理画面から変更）"""
from .models import Setting

DEFAULTS = {
    'facility_name': '',
    'industry': '',
    'dept_label': '部署',
    'week_start': '6',          # 0=月曜始まり / 6=日曜始まり
    'login_password': '1',      # ID とパスワードでのログイン
    'login_link': '1',          # 個人URL（パスワードなし）でのログイン
    'exchange_enabled': '1',
    'exchange_approval': '1',   # 交換・代行の成立に管理者の承認が必要
    'leave_enabled': '1',
    'staff_view_all': '1',      # 職員が同じ部署の全員のシフトを見られる
    'setup_done': '',
    'demo_last_reset': '',
}

_cache = {}


def load():
    _cache.clear()
    for s in Setting.select():
        _cache[s.key] = s.value


def get(key):
    if not _cache:
        load()
    return _cache.get(key, DEFAULTS.get(key, ''))


def flag(key):
    return get(key) in ('1', 'true', 'on', 'yes')


def set_many(values):
    for k, v in values.items():
        v = '' if v is None else str(v)
        Setting.insert(key=k, value=v).on_conflict_replace().execute()
        _cache[k] = v


def all_settings():
    if not _cache:
        load()
    d = dict(DEFAULTS)
    d.update(_cache)
    return d

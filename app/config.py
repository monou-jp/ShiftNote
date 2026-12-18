# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""設定の読み込み。

優先順位: 環境変数 (SHIFTNOTE_*) > config.ini > 既定値
config.ini はプロジェクト直下に置きます（config.sample.ini をコピー）。
"""
import configparser
import os
import secrets
import sys
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS = {
    'app': {
        'name': 'ShiftNote',
        'data_dir': 'data',
        'secret_key': '',
        'base_path': '',
        'static_url': '',
        'debug': 'false',
        'demo': 'false',
        'demo_reset_hours': '24',
        'sqlite_journal_mode': 'delete',
        'timezone': 'Asia/Tokyo',
        'source_url': '',
    },
    'security': {
        'session_hours': '12',
        'link_session_days': '30',
        'cookie_secure': 'auto',
        'login_max_failures': '8',
        'login_lock_minutes': '15',
        'trust_proxy': 'false',
        'setup_token': '',
    },
    'mail': {
        'enabled': 'false',
        'smtp_host': '',
        'smtp_port': '587',
        'smtp_user': '',
        'smtp_password': '',
        'smtp_starttls': 'true',
        'smtp_ssl': 'false',
        'from_addr': '',
        'public_url': '',
    },
}


class Config(object):
    def __init__(self, path=None):
        self.path = path or os.environ.get('SHIFTNOTE_CONFIG') or os.path.join(BASE_DIR, 'config.ini')
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_dict(DEFAULTS)
        if os.path.exists(self.path):
            cp.read(self.path, encoding='utf-8')
        self._cp = cp

    def get(self, section, key):
        env = 'SHIFTNOTE_%s_%s' % (section.upper(), key.upper())
        if env in os.environ:
            return os.environ[env]
        return self._cp.get(section, key, fallback='')

    def getbool(self, section, key):
        return str(self.get(section, key)).strip().lower() in ('1', 'true', 'yes', 'on')

    def getint(self, section, key):
        try:
            return int(self.get(section, key))
        except (TypeError, ValueError):
            return int(DEFAULTS[section][key])

    # --- よく使う値 ---
    @property
    def app_name(self):
        return self.get('app', 'name') or 'ShiftNote'

    @property
    def data_dir(self):
        d = self.get('app', 'data_dir') or 'data'
        if not os.path.isabs(d):
            d = os.path.join(BASE_DIR, d)
        return d

    @property
    def db_path(self):
        return os.path.join(self.data_dir, 'shiftnote.sqlite3')

    @property
    def demo(self):
        return self.getbool('app', 'demo')

    @property
    def debug(self):
        return self.getbool('app', 'debug')

    @property
    def secret_key(self):
        key = self.get('app', 'secret_key')
        if key:
            return key
        # 未設定なら data/secret.key に自動生成して保存
        path = os.path.join(self.data_dir, 'secret.key')
        if os.path.exists(path):
            with open(path, 'r') as f:
                key = f.read().strip()
            if key:
                return key
        key = secrets.token_hex(32)
        os.makedirs(self.data_dir, exist_ok=True)
        with open(path, 'w') as f:
            f.write(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return key


config = Config()


POSIX_FALLBACK = {'Asia/Tokyo': 'JST-9', 'Japan': 'JST-9'}


def apply_timezone():

    """[app] timezone を、日時の計算（締切・今日の日付など）に使うタイムゾーンとして設定する。

    Linux / macOS では環境変数 TZ を設定して反映します。Windows では反映できないため、
    OS のタイムゾーン設定をそのまま使います（日本で動かすサーバなら通常は問題ありません）。
    """
    tz = (config.get('app', 'timezone') or '').strip()
    if not tz or not hasattr(time, 'tzset'):
        return False
    # タイムゾーンデータ（tzdata）が入っていない環境でも日本時間にできるよう、POSIX 形式に置き換える
    if tz in POSIX_FALLBACK and not os.path.exists(os.path.join('/usr/share/zoneinfo', tz)):
        tz = POSIX_FALLBACK[tz]
    if os.environ.get('TZ') != tz:
        os.environ['TZ'] = tz
        try:
            time.tzset()
        except Exception as e:  # pragma: no cover
            print('timezone error: %s' % e, file=sys.stderr)
            return False
    return True

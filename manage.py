# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""コマンドライン管理ツール

  python manage.py create-admin <ID> <氏名>     管理者を追加（パスワードは対話入力）
  python manage.py reset-password <ID>          パスワードを再設定
  python manage.py backup [保存先ディレクトリ]   DBをバックアップ（30世代まで保持）
  python manage.py remind [--days 2]            締切が近い募集の未提出者にお知らせ（cron 用）
  python manage.py cleanup [--days 365]         古いお知らせ・ログイン記録・操作ログを削除（cron 用）
  python manage.py check                        設定とデータ保存先を確認する
  python manage.py demo-reset                   デモデータを作り直す
"""
import argparse
import datetime
import getpass
import glob
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
sys.path.insert(0, HERE)

from app.config import config, apply_timezone  # noqa: E402
from app import models as M  # noqa: E402
from app import security as sec  # noqa: E402
from app import settings as st  # noqa: E402


def _init():
    apply_timezone()
    M.init_db(config.db_path, config.get('app', 'sqlite_journal_mode'))
    st.load()


def _ask_password():
    while True:
        pw = getpass.getpass('パスワード（8文字以上）: ')
        if len(pw) < 8:
            print('8文字以上にしてください。')
            continue
        if pw != getpass.getpass('もう一度: '):
            print('一致しません。')
            continue
        return pw


def cmd_create_admin(a):
    _init()
    if M.User.select().where(M.User.login_id == a.login_id).exists():
        sys.exit('その ID はすでに使われています。')
    M.User.create(login_id=a.login_id, name=a.name, role='admin', password_hash=sec.hash_password(_ask_password()),
                  login_token=sec.new_token())
    print('管理者 %s を作成しました。' % a.login_id)


def cmd_reset_password(a):
    _init()
    u = M.User.get_or_none(M.User.login_id == a.login_id)
    if not u:
        sys.exit('職員が見つかりません。')
    u.password_hash = sec.hash_password(_ask_password())
    u.session_version += 1
    u.save()
    print('%s のパスワードを変更しました。' % u.login_id)


def cmd_backup(a):
    apply_timezone()
    if not os.path.exists(config.db_path):
        sys.exit('データベースがまだありません: %s' % config.db_path)
    dest = a.dir or os.path.join(config.data_dir, 'backups')
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, 'shiftnote_%s.sqlite3' % datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    src = sqlite3.connect(config.db_path)
    dst = sqlite3.connect(path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    files = sorted(glob.glob(os.path.join(dest, 'shiftnote_*.sqlite3')))
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    if a.keep > 0:
        for old in files[:-a.keep]:
            os.remove(old)
    print(path)


def cmd_remind(a):
    _init()
    from app import mailer
    now = M.now()
    limit = now + datetime.timedelta(days=a.days)
    q = M.Period.select().where((M.Period.status == 'open') & (M.Period.deadline >= now) & (M.Period.deadline <= limit))
    total = 0
    for p in q:
        done = set(s.user_id for s in M.Submission.select().where(
            (M.Submission.period == p) & (M.Submission.submitted_at.is_null(False))))
        users = M.User.select().where(M.User.active == True)  # noqa: E712
        if p.department_id:
            users = users.where(M.User.department == p.department_id)
        msg = '「%s」のシフト希望の締切が近づいています（%s）' % (p.title, p.deadline.strftime('%m/%d %H:%M'))
        for u in users:
            if u.id in done:
                continue
            # 同じ日に同じ催促を二重に送らない（cron の重複実行対策）
            if M.Notification.select().where((M.Notification.user == u) & (M.Notification.message == msg) &
                                             (M.Notification.created_at >= now - datetime.timedelta(hours=20))).exists():
                continue
            M.Notification.create(user=u, message=msg, link='/requests/%d' % p.id)
            mailer.send_notification(u, msg, '/requests/%d' % p.id)
            total += 1
    print('%d 件のお知らせを送りました。' % total)


def cmd_cleanup(a):
    """古いデータの整理。お知らせ（既読）と操作ログは --days 日より前、ログイン記録は30日より前を削除"""
    _init()
    limit = M.now() - datetime.timedelta(days=a.days)
    n1 = M.Notification.delete().where((M.Notification.is_read == True) &  # noqa: E712
                                       (M.Notification.created_at < limit)).execute()
    n2 = M.LoginAttempt.delete().where(M.LoginAttempt.created_at < M.now() - datetime.timedelta(days=30)).execute()
    n3 = 0
    if a.audit:
        n3 = M.AuditLog.delete().where(M.AuditLog.created_at < limit).execute()
    M.db.execute_sql('VACUUM')
    print('お知らせ %d 件・ログイン記録 %d 件・操作ログ %d 件を削除しました。' % (n1, n2, n3))


def cmd_check(a):
    """設置後の確認用。設定値（パスワード類は伏せる）と保存先の書き込み可否を表示する"""
    import time
    apply_timezone()
    print('config.ini       : %s (%s)' % (config.path, 'あり' if os.path.exists(config.path) else 'なし・既定値で動作'))
    print('data_dir         : %s' % config.data_dir)
    ok = os.path.isdir(config.data_dir) and os.access(config.data_dir, os.W_OK)
    print('  書き込み       : %s' % ('OK' if ok else 'できません（フォルダを作成し、権限を確認してください）'))
    print('database         : %s (%s)' % (config.db_path, 'あり' if os.path.exists(config.db_path) else 'まだありません'))
    print('timezone         : %s（現在時刻 %s）' % (config.get('app', 'timezone') or 'OS の設定',
                                               time.strftime('%Y-%m-%d %H:%M %Z')))
    key_src = 'config.ini で指定' if config.get('app', 'secret_key') else \
        os.path.join(config.data_dir, 'secret.key') + '（自動生成）'
    print('secret_key       : %s' % key_src)
    print('debug            : %s' % config.debug)
    print('demo             : %s' % config.demo)
    print('setup_token      : %s' % ('設定あり' if config.get('security', 'setup_token') else 'なし'))
    print('mail             : %s' % ('有効' if config.getbool('mail', 'enabled') else '無効'))
    if config.debug:
        print('※ debug = true はエラー詳細が画面に出ます。本番では false にしてください。')
    if config.demo:
        print('※ demo = true は誰でも管理者としてログインできます。公開デモ以外では false にしてください。')


def cmd_demo_reset(a):
    _init()
    from app import demo
    demo.reset()
    print('デモデータを作り直しました（パスワード: %s）。' % demo.DEMO_PASSWORD)


def main():
    ap = argparse.ArgumentParser(description='ShiftNote 管理ツール')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('create-admin')
    p.add_argument('login_id')
    p.add_argument('name')
    p.set_defaults(func=cmd_create_admin)
    p = sub.add_parser('reset-password')
    p.add_argument('login_id')
    p.set_defaults(func=cmd_reset_password)
    p = sub.add_parser('backup')
    p.add_argument('dir', nargs='?')
    p.add_argument('--keep', type=int, default=30)
    p.set_defaults(func=cmd_backup)
    p = sub.add_parser('remind')
    p.add_argument('--days', type=int, default=2)
    p.set_defaults(func=cmd_remind)
    p = sub.add_parser('cleanup')
    p.add_argument('--days', type=int, default=365)
    p.add_argument('--audit', action='store_true', help='操作ログも削除する')
    p.set_defaults(func=cmd_cleanup)
    p = sub.add_parser('check')
    p.set_defaults(func=cmd_check)
    p = sub.add_parser('demo-reset')

    p.set_defaults(func=cmd_demo_reset)
    a = ap.parse_args()
    if not getattr(a, 'func', None):
        ap.print_help()
        return
    a.func(a)


if __name__ == '__main__':
    main()

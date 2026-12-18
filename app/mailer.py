# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""メール送信（任意）。config.ini の [mail] enabled = true のときだけ送ります。"""
import smtplib
import sys
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr

from .config import config


def enabled():
    return config.getbool('mail', 'enabled') and bool(config.get('mail', 'smtp_host')) and not config.demo


def send(to, subject, body):
    if not enabled() or not to:
        return False
    if any(c in to for c in '\r\n,;<>'):   # ヘッダインジェクション・複数宛先の混入を防ぐ
        return False
    subject = subject.replace('\r', ' ').replace('\n', ' ')
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'] = Header(subject, 'utf-8')
    msg['From'] = formataddr((str(Header(config.app_name, 'utf-8')), config.get('mail', 'from_addr')))
    msg['To'] = to
    host = config.get('mail', 'smtp_host')
    port = config.getint('mail', 'smtp_port')
    try:
        import ssl
        ctx = ssl.create_default_context()
        if config.getbool('mail', 'smtp_ssl'):
            server = smtplib.SMTP_SSL(host, port, timeout=15, context=ctx)
        else:
            server = smtplib.SMTP(host, port, timeout=15)
            if config.getbool('mail', 'smtp_starttls'):
                server.starttls(context=ctx)

        user = config.get('mail', 'smtp_user')
        if user:
            server.login(user, config.get('mail', 'smtp_password'))
        server.sendmail(config.get('mail', 'from_addr'), [to], msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print('mail error: %s' % e, file=sys.stderr)
        return False


def send_notification(user, message, link=''):
    if not enabled() or not user.email:
        return False
    body = message + '\n'
    pub = config.get('mail', 'public_url')
    if link and pub:
        body += '\n' + pub.rstrip('/') + link + '\n'
    body += '\n-- \n%s（自動送信）\n' % config.app_name
    return send(user.email, '[%s] %s' % (config.app_name, message[:40]), body)

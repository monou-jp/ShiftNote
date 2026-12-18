# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""ログイン・初期設定・アカウント・カレンダー配信"""
import datetime
import hashlib
import hmac
import re

import bottle
from bottle import request, response

from .config import config
from . import models as M
from . import security as sec
from . import settings as st
from . import services as S
from .presets import PRESETS, PRESET_ORDER, apply_preset
from .web import (app, render, redirect, form, query, login_user, logout_user, current_user,
                  login_required, audit, flash, client_ip, safe_path)

EMAIL_RE = re.compile(r'^[^@\s<>"\',;]+@[^@\s<>"\',;]+\.[^@\s<>"\',;]+$')
# 存在しない ID でもパスワード照合と同じだけ時間をかける（ID の有無を応答時間から推測されないように）
_DUMMY_HASH = sec.hash_password(sec.new_token())


def valid_email(s):
    return bool(s) and len(s) <= 200 and EMAIL_RE.match(s) is not None


def _raw(name):
    """パスワード用：前後の空白も含めてそのまま受け取る（ログイン時と揃える）"""
    return request.forms.getunicode(name) or ''


def _safe_next(nxt):
    return safe_path(nxt)


def _is_locked(login_id):
    since = M.now() - datetime.timedelta(minutes=config.getint('security', 'login_lock_minutes'))
    fails = M.LoginAttempt.select().where((M.LoginAttempt.login_id == login_id) &
                                          (M.LoginAttempt.success == False) &  # noqa: E712
                                          (M.LoginAttempt.created_at >= since)).count()
    ip_fails = M.LoginAttempt.select().where((M.LoginAttempt.ip == client_ip()) &
                                             (M.LoginAttempt.success == False) &  # noqa: E712
                                             (M.LoginAttempt.created_at >= since)).count()
    limit = config.getint('security', 'login_max_failures')
    return fails >= limit or ip_fails >= limit * 4


# ------------------------------------------------------------ 初期設定
def _setup_token_ok():
    expected = config.get('security', 'setup_token')
    if not expected:
        return True
    return hmac.compare_digest(form('setup_token').encode('utf-8'), expected.encode('utf-8'))


@app.route('/setup', method=['GET', 'POST'])
def setup():
    if st.get('setup_done'):
        redirect('/')
    error = None
    if request.method == 'POST':
        facility = form('facility_name')
        preset = form('preset')
        login_id = form('login_id')
        name = form('name')
        pw = request.forms.getunicode('password') or ''
        if not _setup_token_ok():
            error = '初期設定用のトークンが違います（config.ini の [security] setup_token の値を入力してください）。'
        elif M.User.select().exists():
            error = 'すでに初期設定が行われています。'
        elif not facility or not login_id or not name:
            error = '施設名・管理者ID・氏名を入力してください。'
        elif preset not in PRESETS:
            error = '業種を選んでください。'
        elif len(pw) < 8:
            error = 'パスワードは8文字以上にしてください。'
        elif pw != (request.forms.getunicode('password2') or ''):
            error = '確認用パスワードが一致しません。'
        else:
            with M.db.atomic():
                if st.get('setup_done') or M.User.select().exists():
                    redirect('/')
                depts = apply_preset(preset)
                admin = M.User.create(login_id=login_id, name=name, role='admin',
                                      password_hash=sec.hash_password(pw),
                                      department=depts[0] if depts else None,
                                      login_token=sec.new_token())
                st.set_many({'facility_name': facility, 'setup_done': '1'})
            login_user(admin, 'pw')
            audit('setup', '初期設定（%s）' % PRESETS[preset]['label'], admin)
            flash('初期設定が終わりました。次に職員を登録しましょう。')
            redirect('/admin')
    return render('auth/setup.html', presets=[(k, PRESETS[k]) for k in PRESET_ORDER], error=error,
                  f=request.forms.decode() if request.method == 'POST' else {},
                  need_token=bool(config.get('security', 'setup_token')))


# ------------------------------------------------------------ ログイン
@app.route('/login', method=['GET', 'POST'])
def login():
    error = None
    nxt = _safe_next(query('next') or form('next'))
    if current_user() and request.method == 'GET':
        redirect(nxt or '/')
    if request.method == 'POST':
        login_id = form('login_id')
        pw = request.forms.getunicode('password') or ''
        if _is_locked(login_id):
            error = 'ログインの失敗が続いたため、しばらくログインできません。%d分ほど待ってから試してください。' % \
                config.getint('security', 'login_lock_minutes')
        else:
            user = M.User.get_or_none(M.User.login_id == login_id)
            if user is None or not user.password_hash:
                sec.verify_password(pw or 'x', _DUMMY_HASH)
                ok = False
            else:
                ok = user.active and sec.verify_password(pw, user.password_hash)
            if ok and not user.is_manager and not st.flag('login_password'):
                ok = False
                error = 'この施設では個人URLでログインします。URLが分からない場合は管理者に確認してください。'
            M.LoginAttempt.create(login_id=login_id[:100], ip=client_ip(), success=ok)
            # 古い記録は30日で消す
            M.LoginAttempt.delete().where(M.LoginAttempt.created_at < M.now() - datetime.timedelta(days=30)).execute()
            if ok:
                login_user(user, 'pw')
                audit('login', user.login_id, user)
                redirect(nxt or ('/admin' if user.is_manager else '/'))
            error = error or 'IDまたはパスワードが違います。'
    demo_users = []
    if config.demo:
        demo_users = list(M.User.select().where(M.User.active == True).order_by(M.User.sort, M.User.id))  # noqa
    return render('auth/login.html', error=error, next=nxt or '', demo_users=demo_users,
                  login_id=form('login_id'))


@app.route('/logout', method=['GET', 'POST'])
def logout():
    logout_user()
    redirect('/login')


@app.route('/k/<token>')
def link_login(token):
    """個人URL。開くとパスワードなしでログインし、トークンをURLから消す"""
    if not st.flag('login_link'):
        bottle.abort(403, 'この施設では個人URLでのログインが無効になっています。')
    user = M.User.get_or_none(M.User.login_token == token)
    if not user or not user.active:
        bottle.abort(404, 'このURLは無効です。新しいURLを管理者に確認してください。')
    login_user(user, 'link')
    audit('login_link', user.login_id, user)
    redirect('/')


@app.route('/demo/login/<uid:int>', method='POST')
def demo_login(uid):
    if not config.demo:
        bottle.abort(404)
    user = M.User.get_or_none(M.User.id == uid)
    if not user:
        bottle.abort(404)
    login_user(user, 'pw')
    redirect('/admin' if user.is_manager else '/')


# ------------------------------------------------------------ アカウント
def ical_token(user):
    raw = 'ical:%d:%d' % (user.id, user.session_version)
    return hmac.new(config.secret_key.encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]


@app.route('/account', method=['GET', 'POST'])
@login_required
def account():
    user = current_user()
    error = None
    if request.method == 'POST':
        action = form('action')
        if action == 'password':
            if config.demo:
                error = 'デモではパスワードを変更できません。'
            elif user.password_hash and not sec.verify_password(request.forms.getunicode('current') or '', user.password_hash):
                error = '現在のパスワードが違います。'
            elif len(_raw('new')) < 8:
                error = '新しいパスワードは8文字以上にしてください。'
            elif _raw('new') != _raw('new2'):
                error = '確認用パスワードが一致しません。'
            else:
                user.password_hash = sec.hash_password(_raw('new'))
                user.session_version += 1
                user.save()
                login_user(user, 'pw')
                audit('password_change', user.login_id)
                flash('パスワードを変更しました。ほかの端末のログインは解除されました。')
                redirect('/account')
        elif action == 'email':
            email = form('email')
            if email and not valid_email(email):
                error = 'メールアドレスの形式が正しくありません。'
            else:
                user.email = email
                user.save()
                flash('メールアドレスを保存しました。' if email else 'メールアドレスを削除しました。')
                redirect('/account')
        elif action == 'logout_all':
            user.session_version += 1
            user.save()
            logout_user()
            redirect('/login')
    from . import mailer
    return render('staff/account.html', error=error, ical_url=_ical_abs(user), mail_enabled=mailer.enabled())


def _ical_abs(user):
    from .web import absolute_url
    return absolute_url('/ical/%d/%s.ics' % (user.id, ical_token(user)))


@app.route('/ical/<uid:int>/<token>.ics')
def ical(uid, token):
    """確定シフトを iPhone / Google カレンダーで購読するための iCalendar"""
    user = M.User.get_or_none(M.User.id == uid)
    if not user or not user.active or not hmac.compare_digest(ical_token(user), token):
        bottle.abort(404)
    today = datetime.date.today()
    start = today - datetime.timedelta(days=60)
    end = today + datetime.timedelta(days=120)
    cells, _ = S.visible_assignments(user, start, end)
    facility = st.get('facility_name') or config.app_name
    tzid = ICS_TZID
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//ShiftNote//Shift//JA', 'CALSCALE:GREGORIAN',
             'METHOD:PUBLISH', 'X-WR-CALNAME:%s シフト' % _ics_escape(facility), 'X-WR-TIMEZONE:' + tzid,
             'BEGIN:VTIMEZONE', 'TZID:' + tzid, 'BEGIN:STANDARD', 'DTSTART:19700101T000000',
             'TZOFFSETFROM:+0900', 'TZOFFSETTO:+0900', 'TZNAME:JST', 'END:STANDARD', 'END:VTIMEZONE']
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    for d, a in sorted(cells.items()):
        t = a.shift_type
        if t.kind == 'off':
            continue
        lines.append('BEGIN:VEVENT')
        lines.append('UID:shiftnote-%d-%s@%s' % (user.id, d.isoformat(), "shiftnote"))
        lines.append('DTSTAMP:' + stamp)
        if t.start_time and t.end_time:
            sh, sm = t.start_time.split(':')
            eh, em = t.end_time.split(':')
            s_dt = datetime.datetime(d.year, d.month, d.day, int(sh), int(sm))
            e_dt = datetime.datetime(d.year, d.month, d.day, int(eh), int(em))
            if e_dt <= s_dt:
                e_dt += datetime.timedelta(days=1)
            lines.append('DTSTART;TZID=%s:%s' % (tzid, s_dt.strftime('%Y%m%dT%H%M%S')))
            lines.append('DTEND;TZID=%s:%s' % (tzid, e_dt.strftime('%Y%m%dT%H%M%S')))
        else:
            lines.append('DTSTART;VALUE=DATE:' + d.strftime('%Y%m%d'))
            lines.append('DTEND;VALUE=DATE:' + (d + datetime.timedelta(days=1)).strftime('%Y%m%d'))
        summary = t.name + (' ' + a.note if a.note else '')
        lines.append('SUMMARY:' + _ics_escape(summary))
        lines.append('END:VEVENT')
    lines.append('END:VCALENDAR')
    response.content_type = 'text/calendar; charset=utf-8'
    response.set_header('Cache-Control', 'private, max-age=900')
    return '\r\n'.join(_ics_fold(x) for x in lines) + '\r\n'


# iCalendar の勤務時刻は日本時間（JST, 夏時間なし）として出力する
ICS_TZID = 'Asia/Tokyo'


def _ics_escape(s):
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    return s.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')


def _ics_fold(line):
    """RFC 5545: 1行75オクテットを超える場合は折り返す（UTF-8 の文字の途中では切らない）"""
    if len(line.encode('utf-8')) <= 75:
        return line
    out, cur, size = [], '', 0
    for ch in line:
        n = len(ch.encode('utf-8'))
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = '', 0
        cur += ch
        size += n
    out.append(cur)
    return '\r\n '.join(out)

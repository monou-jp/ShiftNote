# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""Bottle アプリ本体・共通処理（URL生成、セッション、CSRF、テンプレート）"""
import datetime
import functools
import json
import os
import posixpath
import sys
import threading
from urllib.parse import urlencode

import bottle
from bottle import request, response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .config import config, BASE_DIR
from . import models as M
from . import security as sec
from . import settings as st
from .holidays import holiday_name

APP_VERSION = '2.1.0'
SOURCE_URL_DEFAULT = 'https://github.com/monou-jp/ShiftNote'
WEEKDAYS = ['月', '火', '水', '木', '金', '土', '日']

bottle.BaseRequest.MEMFILE_MAX = 4 * 1024 * 1024
app = bottle.Bottle()

_db_lock = threading.Lock()
_db_ready = {'done': False}


def ensure_db():
    if _db_ready['done']:
        M.db.connect(reuse_if_open=True)
        return
    with _db_lock:
        if not _db_ready['done']:
            M.init_db(config.db_path, config.get('app', 'sqlite_journal_mode'))
            _db_ready['done'] = True


# ------------------------------------------------------------------ URL
def is_cgi():
    return 'GATEWAY_INTERFACE' in os.environ and 'CGI' in os.environ.get('GATEWAY_INTERFACE', '')


def base_path():
    """アプリの URL 接頭辞。CGI なら /dir/index.cgi、WSGI なら マウント位置"""
    bp = config.get('app', 'base_path')
    if bp:
        return bp.rstrip('/')
    return request.script_name.rstrip('/')


def app_root():
    """index.cgi が置かれたディレクトリの URL（Cookie の path と静的ファイルに使う）"""
    sn = request.script_name.rstrip('/')
    last = sn.rsplit('/', 1)[-1]
    if last.endswith('.cgi') or last.endswith('.py') or last.endswith('.wsgi'):
        sn = posixpath.dirname(sn)
    return sn.rstrip('/')


def url(path='/', **query):
    if not path.startswith('/'):
        path = '/' + path
    u = base_path() + path
    q = dict((k, v) for k, v in query.items() if v is not None and v != '')
    if q:
        u += '?' + urlencode(q)
    return u


def static_url(path):
    su = config.get('app', 'static_url')
    if su:
        root = su.rstrip('/')
    else:
        root = app_root() + '/static'
    fp = os.path.join(BASE_DIR, 'static', path)
    try:
        v = int(os.path.getmtime(fp))
    except OSError:
        v = 0
    return '%s/%s?v=%d' % (root, path, v)


def absolute_url(path):
    pub = config.get('mail', 'public_url')
    if pub:
        return pub.rstrip('/') + path
    parts = request.urlparts
    return '%s://%s%s' % (parts.scheme, parts.netloc, url(path))


def safe_path(path):
    """アプリ内のパス（/ で始まり、別サイトへ飛ばないもの）だけを返す。それ以外は None"""
    if not path or not isinstance(path, str):
        return None
    if not path.startswith('/') or path.startswith('//') or '\\' in path:
        return None
    if any(ord(c) < 32 for c in path):
        return None
    return path


def redirect(path, **query):
    """アプリ内のパスへリダイレクトする（外部 URL へは飛ばさない＝オープンリダイレクト対策）"""
    bottle.redirect(url(safe_path(path) or '/', **query))


# ------------------------------------------------------------------ フォーム
def form(name, default=''):
    v = request.forms.getunicode(name)
    if v is None:
        return default
    return v.strip()


def form_list(name):
    return [v for v in request.forms.decode().getall(name)]


def form_int(name, default=None):
    v = form(name)
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def form_bool(name):
    return form(name) in ('1', 'on', 'true', 'yes')


def query(name, default=''):
    v = request.query.getunicode(name)
    return default if v is None else v.strip()


def query_int(name, default=None):
    try:
        return int(query(name))
    except (TypeError, ValueError):
        return default


def parse_date(s, default=None):
    try:
        return datetime.datetime.strptime(s, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return default


def parse_datetime(s, default=None):
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.datetime.strptime(s, fmt)
        except (TypeError, ValueError):
            pass
    return default


def valid_time(s):
    try:
        h, m = s.split(':')
        return 0 <= int(h) <= 23 and 0 <= int(m) <= 59 and len(m) == 2
    except (ValueError, AttributeError):
        return False


# ------------------------------------------------------------------ Cookie
def cookie_path():
    return (app_root() or '') + '/'


def cookie_secure():
    mode = config.get('security', 'cookie_secure').lower()
    if mode in ('true', '1', 'yes'):
        return True
    if mode in ('false', '0', 'no'):
        return False
    return request.urlparts.scheme == 'https'


def set_cookie(name, value, max_age=None):
    kw = dict(path=cookie_path(), httponly=True, samesite='lax', secure=cookie_secure())
    if max_age:
        kw['max_age'] = max_age
    response.set_cookie(name, value, **kw)


def delete_cookie(name):
    response.delete_cookie(name, path=cookie_path())


# ------------------------------------------------------------------ セッション
SESSION_COOKIE = 'kb_s'


def login_user(user, via='pw'):
    data = {'u': user.id, 'v': user.session_version, 'i': sec.timestamp(), 'via': via}
    if via == 'link':
        max_age = config.getint('security', 'link_session_days') * 86400
    else:
        max_age = config.getint('security', 'session_hours') * 3600
    data['e'] = data['i'] + max_age
    set_cookie(SESSION_COOKIE, sec.sign(config.secret_key, data), max_age=max_age)
    user.last_login = M.now()
    user.save()
    request.environ['shiftnote.session'] = data
    request.environ['shiftnote.user'] = user


def logout_user():
    delete_cookie(SESSION_COOKIE)
    request.environ['shiftnote.user'] = None
    request.environ['shiftnote.session'] = None


def _load_session():
    data = sec.unsign(config.secret_key, request.get_cookie(SESSION_COOKIE))
    if not data or data.get('e', 0) < sec.timestamp():
        return None, None
    try:
        user = M.User.get_by_id(data['u'])
    except M.User.DoesNotExist:
        return None, None
    if not user.active or user.session_version != data.get('v'):
        return None, None
    if data.get('via') == 'link' and not st.flag('login_link'):
        return None, None
    return user, data


def current_user():
    return request.environ.get('shiftnote.user')


def current_session():
    return request.environ.get('shiftnote.session') or {}


def csrf_token():
    sess = current_session()
    if sess:
        return sec.csrf_for(config.secret_key, 's:%s:%s' % (sess.get('u'), sess.get('i')))
    anon = request.environ.get('shiftnote.anon')
    if not anon:
        anon = request.get_cookie('kb_a')
        if not anon:
            anon = sec.new_token(12)
            set_cookie('kb_a', anon)
        request.environ['shiftnote.anon'] = anon
    return sec.csrf_for(config.secret_key, 'a:' + anon)


# ------------------------------------------------------------------ フラッシュメッセージ
def flash(message, kind='ok'):
    items = request.environ.setdefault('shiftnote.flash_out', [])
    items.append([kind, message])
    set_cookie('kb_f', sec.sign(config.secret_key, {'m': items}))


def pop_flashes():
    data = sec.unsign(config.secret_key, request.get_cookie('kb_f'))
    if data and not request.environ.get('shiftnote.flash_out'):
        delete_cookie('kb_f')
        return data.get('m', [])
    return []


# ------------------------------------------------------------------ テンプレート
def _jdate(d, with_year=False):
    if not d:
        return ''
    if isinstance(d, datetime.datetime):
        d = d.date()
    s = '%d/%d(%s)' % (d.month, d.day, WEEKDAYS[d.weekday()])
    if with_year:
        s = '%d/' % d.year + s
    return s


def _jdatetime(dt):
    if not dt:
        return ''
    return '%d/%d(%s) %02d:%02d' % (dt.month, dt.day, WEEKDAYS[dt.weekday()], dt.hour, dt.minute)


def _days_left(dt):
    if not dt:
        return None
    return dt - M.now()


def _num(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


# < > & と行区切り文字 (U+2028/2029) を \uXXXX 形式に置き換える（JSON としても JavaScript としても同じ値）
_SCRIPT_ESCAPES = dict((c, '\\u%04x' % c) for c in (0x3c, 0x3e, 0x26, 0x2028, 0x2029))


def script_json(obj):
    """<script> 内に埋め込む JSON。</script> や <!-- で抜け出せないよう < > & をエスケープする"""
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    s = s.translate(_SCRIPT_ESCAPES)
    return Markup(s)


def source_url():
    """AGPL 第13条：ネットワーク越しの利用者に対応するソースコードの入手先を示す"""
    return config.get('app', 'source_url') or SOURCE_URL_DEFAULT


jenv = Environment(loader=FileSystemLoader(os.path.join(BASE_DIR, 'templates')),
                   autoescape=select_autoescape(['html']), trim_blocks=True, lstrip_blocks=True)
jenv.filters['jdate'] = _jdate
jenv.filters['jdatetime'] = _jdatetime
jenv.filters['num'] = _num
jenv.filters['script_json'] = script_json
jenv.globals.update(url=url, static=static_url, csrf_token=csrf_token, WEEKDAYS=WEEKDAYS,
                    holiday_name=holiday_name, days_left=_days_left, APP_VERSION=APP_VERSION,
                    source_url=source_url)


def render(name, **ctx):
    user = current_user()
    unread = 0
    if user:
        unread = M.Notification.select().where((M.Notification.user == user) &
                                               (M.Notification.is_read == False)).count()  # noqa: E712
    base = dict(
        app_name=config.app_name, user=user, session=current_session(), S=st.all_settings(),
        demo=config.demo, cgi=is_cgi(), flashes=pop_flashes(), unread=unread,
        today=datetime.date.today(), now=M.now(), path=request.path,
    )
    base.update(ctx)
    return jenv.get_template(name).render(**base)


# ------------------------------------------------------------------ 権限
def _here():
    """アプリ内のパス（CGI のスクリプト名を含まない）＋クエリ"""
    qs = request.query_string
    return request.path + ('?' + qs if qs else '')


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            nxt = _here() if request.method == 'GET' else ''
            redirect('/login', next=nxt)
        return fn(*a, **kw)
    return wrapper


def manager_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        user = current_user()
        if not user:
            redirect('/login', next=_here() if request.method == 'GET' else '')
        if not user.is_manager:
            bottle.abort(403, 'この画面は管理者・責任者だけが使えます。')
        if current_session().get('via') != 'pw':
            bottle.abort(403, '管理画面を使うには、IDとパスワードでログインし直してください。')
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        user = current_user()
        if not user:
            redirect('/login')
        if not user.is_admin or current_session().get('via') != 'pw':
            bottle.abort(403, 'この画面は管理者だけが使えます。')
        return fn(*a, **kw)
    return wrapper


def managed_departments(user):
    """責任者が扱える部署（管理者は全部署 = None）"""
    if user.is_admin:
        return None
    return [user.department_id] if user.department_id else []


def can_manage_user(manager, target):
    """manager が target の職員情報を編集・承認できるか。

    管理者はすべての職員を扱えます。責任者が扱えるのは、自分自身と、自分の部署の「職員」権限の人だけです
    （ほかの責任者や管理者のパスワード・個人URLを変えて乗っ取ることを防ぐため）。
    """
    if manager.is_admin:
        return True
    if target.id == manager.id:
        return True
    depts = managed_departments(manager) or []
    return target.department_id in depts and target.role == 'staff'


# ------------------------------------------------------------------ ログ・通知
def client_ip():
    """接続元 IP。リバースプロキシの後ろで動かす場合は [security] trust_proxy = true にする"""
    if config.getbool('security', 'trust_proxy'):
        xff = request.environ.get('HTTP_X_FORWARDED_FOR') or ''
        # 最後の値が、信頼できるプロキシが付けた接続元
        parts = [p.strip() for p in xff.split(',') if p.strip()]
        if parts:
            return parts[-1][:64]
    return (request.environ.get('REMOTE_ADDR') or '')[:64]


def audit(action, detail='', user=None):
    try:
        M.AuditLog.create(user=user or current_user(), action=action, detail=detail[:2000], ip=client_ip())
    except Exception as e:  # ログ失敗で処理を止めない
        print('audit error: %s' % e, file=sys.stderr)


def notify(user, message, link=''):
    M.Notification.create(user=user, message=message[:250], link=link)
    from . import mailer
    mailer.send_notification(user, message, link)


# ------------------------------------------------------------------ フック
OPEN_PATHS = ('/login', '/setup', '/k/', '/static/', '/ical/', '/demo/')


@app.hook('before_request')
def _before():
    ensure_db()
    st.load()
    if config.demo:
        from . import demo
        demo.maybe_reset()
        st.load()
    user, sess = _load_session()
    request.environ['shiftnote.user'] = user
    request.environ['shiftnote.session'] = sess
    path = request.path
    if (not st.get('setup_done') and not path.startswith('/setup') and not path.startswith('/static/')
            and path != '/healthz'):
        redirect('/setup')
    if request.method == 'POST':
        token = request.headers.get('X-CSRF-Token') or request.forms.get('_csrf') or ''
        if not sec.hmac.compare_digest(token, csrf_token()):
            bottle.abort(400, '画面の有効期限が切れました。ページを再読み込みしてからもう一度操作してください。')


def _csp():
    extra = ''
    su = config.get('app', 'static_url')
    if su.startswith('http://') or su.startswith('https://'):
        parts = su.split('/')
        extra = ' ' + '/'.join(parts[:3])
    return ("default-src 'self'%(e)s; img-src 'self' data:%(e)s; style-src 'self' 'unsafe-inline'%(e)s; "
            "script-src 'self' 'unsafe-inline'%(e)s; object-src 'none'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'self'" % {'e': extra})


@app.hook('after_request')
def _after():
    response.set_header('X-Frame-Options', 'SAMEORIGIN')
    response.set_header('X-Content-Type-Options', 'nosniff')
    response.set_header('Referrer-Policy', 'same-origin')
    response.set_header('Content-Security-Policy', _csp())
    response.set_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
    if not response.get_header('Cache-Control'):
        response.set_header('Cache-Control', 'no-store')
    try:
        if not M.db.is_closed() and not is_cgi():
            M.db.close()
    except Exception:
        pass


def _error_page(err):
    status = err.status_code
    titles = {403: 'この操作はできません', 404: 'ページが見つかりません', 400: 'もう一度操作してください',
              405: 'この操作はできません', 500: 'エラーが発生しました'}
    body = err.body if isinstance(err.body, str) and status != 500 else ''
    if status == 500:
        print(err.traceback or err.exception, file=sys.stderr)
        body = '処理中にエラーが発生しました。何度も起きる場合は管理者に連絡してください。'
        if config.debug and err.traceback:
            body += '\n\n' + err.traceback
    try:
        return render('error.html', status=status, title=titles.get(status, 'エラー'), message=body)
    except Exception:
        return '<h1>%d</h1><p>%s</p>' % (status, bottle.html_escape(body))


for _code in (400, 403, 404, 405, 500):
    app.error(_code)(_error_page)


@app.route('/healthz')
def _healthz():
    """死活監視用（Docker のヘルスチェックなど）。DB に接続できれば ok を返す"""
    M.db.execute_sql('SELECT 1')
    response.content_type = 'text/plain; charset=utf-8'
    return 'ok\n'


@app.route('/static/<filepath:path>')
def _static(filepath):
    resp = bottle.static_file(filepath, root=os.path.join(BASE_DIR, 'static'))
    resp.set_header('Cache-Control', 'public, max-age=604800')
    return resp

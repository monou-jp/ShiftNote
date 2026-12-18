# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""パスワード・セッション・CSRF"""
import base64
import hashlib
import hmac
import json
import secrets
import time

PBKDF2_ITERATIONS = 150000


def hash_password(password):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('ascii'), PBKDF2_ITERATIONS)
    return 'pbkdf2_sha256$%d$%s$%s' % (PBKDF2_ITERATIONS, salt, dk.hex())


def verify_password(password, stored):
    if not stored or not password:
        return False
    try:
        algo, iters, salt, digest = stored.split('$')
        if algo != 'pbkdf2_sha256':
            return False
        dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('ascii'), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


def new_token(nbytes=18):
    return secrets.token_urlsafe(nbytes)


def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode('ascii')


def _b64d(s):
    pad = '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode('ascii'))


def sign(secret, data):
    """dict を JSON にして HMAC 署名した文字列を返す（pickle は使わない）"""
    raw = json.dumps(data, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
    body = _b64e(raw)
    mac = hmac.new(secret.encode('utf-8'), body.encode('ascii'), hashlib.sha256).hexdigest()
    return body + '.' + mac


def unsign(secret, value):
    if not value or '.' not in value:
        return None
    body, mac = value.rsplit('.', 1)
    good = hmac.new(secret.encode('utf-8'), body.encode('ascii', 'ignore'), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, mac):
        return None
    try:
        return json.loads(_b64d(body).decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None


def csrf_for(secret, seed):
    return hmac.new(secret.encode('utf-8'), ('csrf:' + str(seed)).encode('utf-8'),
                    hashlib.sha256).hexdigest()[:40]


def timestamp():
    return int(time.time())

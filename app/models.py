# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""データモデル（Peewee / SQLite）"""
import datetime
import os

from peewee import (SqliteDatabase, DatabaseProxy, Model, AutoField, CharField, TextField,
                    IntegerField, BooleanField, DateField, DateTimeField, FloatField,
                    ForeignKeyField)

db = DatabaseProxy()

SCHEMA_VERSION = 1


def now():
    return datetime.datetime.now().replace(microsecond=0)


class BaseModel(Model):
    class Meta:
        database = db


class Setting(BaseModel):
    key = CharField(primary_key=True)
    value = TextField(default='')


class Department(BaseModel):
    """部署・病棟・店舗・フロアなど（呼び名は設定で変更可能）"""
    id = AutoField()
    name = CharField()
    sort = IntegerField(default=0)
    active = BooleanField(default=True)


class JobRole(BaseModel):
    """職種（看護師・介護職・ホール・キッチンなど）"""
    id = AutoField()
    name = CharField()
    sort = IntegerField(default=0)
    active = BooleanField(default=True)


class ShiftType(BaseModel):
    """勤務区分。kind: work=勤務 / off=休み / leave=休暇（有給など）"""
    id = AutoField()
    code = CharField()                      # 表で使う短い記号（日・夜・早・L など）
    name = CharField()                      # 正式名（日勤・夜勤・ランチ など）
    kind = CharField(default='work')
    start_time = CharField(null=True)       # 'HH:MM'
    end_time = CharField(null=True)         # 'HH:MM'（翌日にまたがる場合は start より小さい）
    break_minutes = IntegerField(default=0)
    color = CharField(default='#2b4c7e')
    is_night = BooleanField(default=False)  # 夜勤回数の上限チェック対象
    next_type = ForeignKeyField('self', null=True, backref='prev_types', on_delete='SET NULL')
    requestable = BooleanField(default=True)  # 職員が「この勤務を希望」できるか
    paid = BooleanField(default=False)        # 休暇のうち有給扱い（残日数を管理）
    sort = IntegerField(default=0)
    active = BooleanField(default=True)

    @property
    def is_work(self):
        return self.kind == 'work'

    @property
    def time_label(self):
        if self.start_time and self.end_time:
            return '%s〜%s' % (self.start_time, self.end_time)
        return ''

    def minutes(self):
        """実働分数（休憩控除後）"""
        if not (self.start_time and self.end_time):
            return 0
        s = _to_min(self.start_time)
        e = _to_min(self.end_time)
        if e <= s:
            e += 24 * 60
        return max(0, e - s - (self.break_minutes or 0))

    def text_color(self):
        return ideal_text_color(self.color)


def _to_min(hhmm):
    try:
        h, m = hhmm.split(':')
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return 0


def ideal_text_color(hexcolor):
    try:
        h = hexcolor.lstrip('#')
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return '#ffffff'
    lum = (0.299 * r + 0.587 * g + 0.114 * b)
    return '#1b2430' if lum > 150 else '#ffffff'


class User(BaseModel):
    id = AutoField()
    login_id = CharField(unique=True)
    name = CharField()
    kana = CharField(default='')
    email = CharField(default='')
    department = ForeignKeyField(Department, null=True, backref='users', on_delete='SET NULL')
    job_role = ForeignKeyField(JobRole, null=True, backref='users', on_delete='SET NULL')
    employment = CharField(default='full')   # full=常勤 / part=パート・アルバイト
    role = CharField(default='staff')        # admin / manager / staff
    password_hash = CharField(default='')
    login_token = CharField(null=True, unique=True)
    session_version = IntegerField(default=1)
    active = BooleanField(default=True)
    # 勤務条件（期間あたり。空欄は制限なし）
    min_days = IntegerField(null=True)
    max_days = IntegerField(null=True)
    max_consecutive = IntegerField(null=True)
    max_nights = IntegerField(null=True)
    max_hours = IntegerField(null=True)
    allowed_types = CharField(default='')    # 割当可能な勤務区分ID（カンマ区切り、空=すべて）
    sort = IntegerField(default=0)
    note = TextField(default='')
    created_at = DateTimeField(default=now)
    last_login = DateTimeField(null=True)

    @property
    def is_admin(self):
        return self.role == 'admin'

    @property
    def is_manager(self):
        return self.role in ('admin', 'manager')

    @property
    def role_label(self):
        return {'admin': '管理者', 'manager': '責任者', 'staff': '職員'}.get(self.role, self.role)

    @property
    def employment_label(self):
        return {'full': '常勤', 'part': 'パート'}.get(self.employment, self.employment)

    def allowed_type_ids(self):
        return set(int(x) for x in self.allowed_types.split(',') if x.strip().isdigit())


class LoginAttempt(BaseModel):
    id = AutoField()
    login_id = CharField(index=True)
    ip = CharField(default='', index=True)
    success = BooleanField(default=False)
    created_at = DateTimeField(default=now, index=True)


class Period(BaseModel):
    """希望の募集期間（通常は1か月。半月・週単位も可）"""
    id = AutoField()
    title = CharField()
    start_date = DateField()
    end_date = DateField()
    deadline = DateTimeField(null=True)
    department = ForeignKeyField(Department, null=True, backref='periods', on_delete='SET NULL')
    status = CharField(default='open')     # draft=準備中 / open=受付中 / closed=締切 / published=公開済
    message = TextField(default='')        # 職員へのお知らせ
    max_off = IntegerField(default=0)      # 休み希望の上限日数（0=制限なし）
    created_at = DateTimeField(default=now)
    published_at = DateTimeField(null=True)

    STATUS_LABELS = {'draft': '準備中', 'open': '受付中', 'closed': '締切', 'published': '公開済'}

    @property
    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status)

    def dates(self):
        d = self.start_date
        out = []
        while d <= self.end_date:
            out.append(d)
            d += datetime.timedelta(days=1)
        return out

    def is_accepting(self, at=None):
        at = at or now()
        if self.status != 'open':
            return False
        if self.deadline and at > self.deadline:
            return False
        return True

    def covers_user(self, user):
        return self.department_id is None or self.department_id == user.department_id


class Request(BaseModel):
    """職員の希望。kind: off=休み希望 / avail=出勤できる / shift=この勤務を希望"""
    id = AutoField()
    period = ForeignKeyField(Period, backref='requests', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='requests', on_delete='CASCADE')
    date = DateField()
    kind = CharField()
    shift_type = ForeignKeyField(ShiftType, null=True, on_delete='SET NULL')
    time_from = CharField(null=True)
    time_to = CharField(null=True)
    strong = BooleanField(default=False)   # 必ず（有休・通院など動かせない予定）
    note = CharField(default='')

    class Meta:
        indexes = ((('period', 'user', 'date'), True),)


class Submission(BaseModel):
    id = AutoField()
    period = ForeignKeyField(Period, backref='submissions', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='submissions', on_delete='CASCADE')
    submitted_at = DateTimeField(null=True)  # NULL=下書き
    updated_at = DateTimeField(default=now)
    desired_days = IntegerField(null=True)   # 希望する出勤日数
    comment = TextField(default='')

    class Meta:
        indexes = ((('period', 'user'), True),)


class Need(BaseModel):
    """必要人数（曜日別）。weekday: 0=月 … 6=日, 7=祝日・休日"""
    id = AutoField()
    department = ForeignKeyField(Department, null=True, on_delete='CASCADE')
    shift_type = ForeignKeyField(ShiftType, on_delete='CASCADE')
    weekday = IntegerField()
    count = IntegerField(default=0)


class DateNeed(BaseModel):
    """特定日の必要人数（曜日別の値を上書き）"""
    id = AutoField()
    department = ForeignKeyField(Department, null=True, on_delete='CASCADE')
    shift_type = ForeignKeyField(ShiftType, on_delete='CASCADE')
    date = DateField()
    count = IntegerField(default=0)


class ClosedDay(BaseModel):
    """独自の休業日（休診日・年末年始など）。必要人数は「祝日」扱い"""
    id = AutoField()
    date = DateField(unique=True)
    name = CharField(default='')


class Assignment(BaseModel):
    """確定（作成中）シフト"""
    id = AutoField()
    user = ForeignKeyField(User, backref='assignments', on_delete='CASCADE')
    date = DateField(index=True)
    shift_type = ForeignKeyField(ShiftType, on_delete='CASCADE')
    locked = BooleanField(default=False)   # 手入力・休暇承認など（自動作成で上書きしない）
    note = CharField(default='')
    updated_at = DateTimeField(default=now)

    class Meta:
        indexes = ((('user', 'date'), True),)


class LeaveGrant(BaseModel):
    """休暇の付与（年休の付与日数など）"""
    id = AutoField()
    user = ForeignKeyField(User, backref='leave_grants', on_delete='CASCADE')
    leave_type = ForeignKeyField(ShiftType, on_delete='CASCADE')
    days = FloatField()
    granted_on = DateField()
    expires_on = DateField(null=True)
    note = CharField(default='')


class LeaveRequest(BaseModel):
    id = AutoField()
    user = ForeignKeyField(User, backref='leave_requests', on_delete='CASCADE')
    leave_type = ForeignKeyField(ShiftType, on_delete='CASCADE')
    start_date = DateField()
    end_date = DateField()
    part = CharField(default='full')       # full / am / pm
    days = FloatField(default=1)
    reason = TextField(default='')
    status = CharField(default='pending')  # pending / approved / rejected / cancelled
    decided_by = ForeignKeyField(User, null=True, on_delete='SET NULL', backref='+')
    decided_at = DateTimeField(null=True)
    decision_note = TextField(default='')
    created_at = DateTimeField(default=now)

    STATUS_LABELS = {'pending': '承認待ち', 'approved': '承認', 'rejected': '却下', 'cancelled': '取消'}

    @property
    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status)

    @property
    def part_label(self):
        return {'full': '終日', 'am': '午前半休', 'pm': '午後半休'}.get(self.part, '')


class Exchange(BaseModel):
    """勤務の交換・代行依頼。kind: swap=交換 / cover=代わってほしい"""
    id = AutoField()
    requester = ForeignKeyField(User, backref='exchanges', on_delete='CASCADE')
    date = DateField()
    kind = CharField(default='cover')
    target = ForeignKeyField(User, null=True, on_delete='CASCADE', backref='+')   # NULL=同じ部署の誰でも
    responder = ForeignKeyField(User, null=True, on_delete='SET NULL', backref='+')
    swap_date = DateField(null=True)        # 交換の場合、依頼者が代わりに入る日
    message = TextField(default='')
    status = CharField(default='open')      # open / accepted / done / rejected / cancelled
    created_at = DateTimeField(default=now)
    responded_at = DateTimeField(null=True)
    decided_by = ForeignKeyField(User, null=True, on_delete='SET NULL', backref='+')
    decided_at = DateTimeField(null=True)

    STATUS_LABELS = {'open': '募集中', 'accepted': '承認待ち', 'done': '成立',
                     'rejected': '不成立', 'cancelled': '取消'}

    @property
    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status)

    @property
    def kind_label(self):
        return '交換' if self.kind == 'swap' else '代行'


class Notification(BaseModel):
    id = AutoField()
    user = ForeignKeyField(User, backref='notifications', on_delete='CASCADE')
    message = CharField()
    link = CharField(default='')
    is_read = BooleanField(default=False)
    created_at = DateTimeField(default=now, index=True)


class AuditLog(BaseModel):
    id = AutoField()
    user = ForeignKeyField(User, null=True, on_delete='SET NULL', backref='+')
    action = CharField()
    detail = TextField(default='')
    ip = CharField(default='')
    created_at = DateTimeField(default=now, index=True)


ALL_MODELS = [Setting, Department, JobRole, ShiftType, User, LoginAttempt, Period, Request,
              Submission, Need, DateNeed, ClosedDay, Assignment, LeaveGrant, LeaveRequest,
              Exchange, Notification, AuditLog]


def init_db(path, journal_mode='delete'):
    """DB へ接続し、必要ならテーブルを作成する"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    database = SqliteDatabase(path, pragmas={
        'journal_mode': journal_mode or 'delete',
        'foreign_keys': 1,
        'busy_timeout': 8000,
    })
    db.initialize(database)
    database.connect(reuse_if_open=True)
    fresh = not database.table_exists('setting')
    # 新しいバージョンで追加されたテーブルも作る（既存テーブルには触れない）
    database.create_tables(ALL_MODELS, safe=True)
    if fresh:
        Setting.create(key='schema_version', value=str(SCHEMA_VERSION))
    else:
        migrate(database)
    return database


def migrate(database):
    """スキーマのバージョンを上げるときの移行処理をここに追加する。

    例) if ver < 2: database.execute_sql('ALTER TABLE user ADD COLUMN ...')
    """
    row = Setting.get_or_none(Setting.key == 'schema_version')
    ver = int(row.value) if row and row.value.isdigit() else 1
    if ver < SCHEMA_VERSION:  # pragma: no cover  将来の移行用
        Setting.insert(key='schema_version', value=str(SCHEMA_VERSION)).on_conflict_replace().execute()

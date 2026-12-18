# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""業種プリセット。初期設定ウィザードで選ぶと、呼び名・勤務区分・必要人数の初期値が入ります。
どれを選んでも後から管理画面で自由に変更できます。
"""

# 勤務区分: (code, name, kind, start, end, break, color, is_night, requestable, paid, next_code)
PRESETS = {
    'hospital': {
        'label': '病院（病棟）',
        'description': '2交代の夜勤・明け、早出・遅出のある病棟向け',
        'dept_label': '病棟',
        'departments': ['3階東病棟', '4階西病棟'],
        'job_roles': ['看護師', '准看護師', '看護補助者'],
        'shift_types': [
            ('日', '日勤', 'work', '08:30', '17:00', 60, '#2b6cb0', False, True, False, None),
            ('早', '早出', 'work', '07:00', '15:30', 60, '#2f855a', False, True, False, None),
            ('遅', '遅出', 'work', '11:30', '20:00', 60, '#b7791f', False, True, False, None),
            ('夜', '夜勤', 'work', '16:30', '09:00', 120, '#4c3d8f', True, True, False, '明'),
            ('明', '夜勤明け', 'off', None, None, 0, '#9fa8c7', False, False, False, None),
            ('休', '公休', 'off', None, None, 0, '#e8edf3', False, False, False, None),
            ('年', '年次有給休暇', 'leave', None, None, 0, '#d69e2e', False, False, True, None),
            ('特', '特別休暇', 'leave', None, None, 0, '#c4a265', False, False, False, None),
        ],
        # 必要人数 code: [月,火,水,木,金,土,日,祝]
        'needs': {'日': [6, 6, 6, 6, 6, 4, 4, 4], '早': [1, 1, 1, 1, 1, 1, 1, 1],
                  '遅': [1, 1, 1, 1, 1, 1, 1, 1], '夜': [2, 2, 2, 2, 2, 2, 2, 2]},
        'max_off': 3,
    },
    'clinic': {
        'label': 'クリニック・診療所',
        'description': '午前・午後診と休診日がある外来向け',
        'dept_label': '部門',
        'departments': ['外来', '受付・医事'],
        'job_roles': ['看護師', '医療事務', '放射線技師'],
        'shift_types': [
            ('全', '全日', 'work', '08:30', '18:30', 120, '#2b6cb0', False, True, False, None),
            ('前', '午前のみ', 'work', '08:30', '12:30', 0, '#2f855a', False, True, False, None),
            ('後', '午後のみ', 'work', '14:30', '18:30', 0, '#b7791f', False, True, False, None),
            ('休', '休み', 'off', None, None, 0, '#e8edf3', False, False, False, None),
            ('年', '年次有給休暇', 'leave', None, None, 0, '#d69e2e', False, False, True, None),
        ],
        # 木曜・日曜・祝日休診、土曜は午前のみ
        'needs': {'全': [3, 3, 3, 0, 3, 0, 0, 0], '前': [1, 1, 1, 0, 1, 3, 0, 0]},
        'max_off': 0,
    },
    'care': {
        'label': '介護施設',
        'description': '早番・日勤・遅番・夜勤のユニット型施設向け',
        'dept_label': 'ユニット',
        'departments': ['さくらユニット', 'もみじユニット'],
        'job_roles': ['介護福祉士', '介護職員', '看護職員'],
        'shift_types': [
            ('早', '早番', 'work', '07:00', '16:00', 60, '#2f855a', False, True, False, None),
            ('日', '日勤', 'work', '09:00', '18:00', 60, '#2b6cb0', False, True, False, None),
            ('遅', '遅番', 'work', '11:00', '20:00', 60, '#b7791f', False, True, False, None),
            ('夜', '夜勤', 'work', '17:00', '10:00', 120, '#4c3d8f', True, True, False, '明'),
            ('明', '夜勤明け', 'off', None, None, 0, '#9fa8c7', False, False, False, None),
            ('休', '公休', 'off', None, None, 0, '#e8edf3', False, False, False, None),
            ('年', '年次有給休暇', 'leave', None, None, 0, '#d69e2e', False, False, True, None),
        ],
        'needs': {'早': [1] * 8, '日': [2, 2, 2, 2, 2, 1, 1, 1], '遅': [1] * 8, '夜': [1] * 8},
        'max_off': 4,
    },
    'restaurant': {
        'label': '飲食店',
        'description': 'ランチ・ディナー帯で動くアルバイト中心の店舗向け',
        'dept_label': '店舗',
        'departments': ['本店'],
        'job_roles': ['ホール', 'キッチン'],
        'shift_types': [
            ('L', 'ランチ', 'work', '10:30', '15:00', 0, '#c05621', False, True, False, None),
            ('D', 'ディナー', 'work', '17:00', '22:30', 0, '#2c5282', False, True, False, None),
            ('通', '通し', 'work', '10:30', '22:30', 120, '#553c9a', False, True, False, None),
            ('休', '休み', 'off', None, None, 0, '#e8edf3', False, False, False, None),
            ('有', '有給休暇', 'leave', None, None, 0, '#d69e2e', False, False, True, None),
        ],
        'needs': {'L': [2, 2, 2, 2, 3, 4, 4, 4], 'D': [3, 3, 3, 3, 4, 5, 4, 4], '通': [1] * 8},
        'max_off': 0,
    },
    'office': {
        'label': '一般企業・小売店',
        'description': '早番・遅番のある事務所や店舗向け',
        'dept_label': '部署',
        'departments': ['店舗スタッフ', '事務'],
        'job_roles': ['正社員', 'パート'],
        'shift_types': [
            ('日', '日勤', 'work', '09:00', '18:00', 60, '#2b6cb0', False, True, False, None),
            ('早', '早番', 'work', '08:00', '17:00', 60, '#2f855a', False, True, False, None),
            ('遅', '遅番', 'work', '12:00', '21:00', 60, '#b7791f', False, True, False, None),
            ('休', '休み', 'off', None, None, 0, '#e8edf3', False, False, False, None),
            ('有', '有給休暇', 'leave', None, None, 0, '#d69e2e', False, False, True, None),
        ],
        'needs': {'日': [2, 2, 2, 2, 2, 1, 1, 1], '早': [1] * 8, '遅': [1] * 8},
        'max_off': 0,
    },
}

PRESET_ORDER = ['hospital', 'clinic', 'care', 'restaurant', 'office']


def apply_preset(key, with_departments=True):
    """プリセットをDBへ投入する（空のDBに対して使う想定）"""
    from .models import Department, JobRole, ShiftType, Need
    from . import settings as st
    p = PRESETS[key]
    st.set_many({'industry': key, 'dept_label': p['dept_label']})
    depts = []
    if with_departments:
        for i, name in enumerate(p['departments']):
            depts.append(Department.create(name=name, sort=i))
    for i, name in enumerate(p['job_roles']):
        JobRole.create(name=name, sort=i)
    by_code = {}
    for i, t in enumerate(p['shift_types']):
        code, name, kind, s, e, brk, color, night, reqable, paid, _next = t
        by_code[code] = ShiftType.create(code=code, name=name, kind=kind, start_time=s, end_time=e,
                                         break_minutes=brk, color=color, is_night=night,
                                         requestable=reqable, paid=paid, sort=i)
    for t in p['shift_types']:
        if t[10] and t[10] in by_code:
            st_obj = by_code[t[0]]
            st_obj.next_type = by_code[t[10]]
            st_obj.save()
    targets = depts or [None]
    for d in targets:
        for code, counts in p['needs'].items():
            for wd, c in enumerate(counts):
                Need.create(department=d, shift_type=by_code[code], weekday=wd, count=c)
    return depts

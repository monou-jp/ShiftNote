# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""日本の祝日（2020年以降の制度に基づく計算。外部ライブラリ・ネット接続不要）

祝日法が改正された場合はこのファイルを更新してください。
施設独自の休業日は管理画面の「休業日」で登録できます。
"""
import datetime
from functools import lru_cache


def _nth_monday(year, month, n):
    d = datetime.date(year, month, 1)
    offset = (0 - d.weekday()) % 7
    return d + datetime.timedelta(days=offset + 7 * (n - 1))


def _spring_equinox(y):
    return int(20.8431 + 0.242194 * (y - 1980) - int((y - 1980) / 4))


def _autumn_equinox(y):
    return int(23.2488 + 0.242194 * (y - 1980) - int((y - 1980) / 4))


@lru_cache(maxsize=64)
def holidays_of_year(year):
    D = datetime.date
    h = {}
    h[D(year, 1, 1)] = '元日'
    h[_nth_monday(year, 1, 2)] = '成人の日'
    h[D(year, 2, 11)] = '建国記念の日'
    if year >= 2020:
        h[D(year, 2, 23)] = '天皇誕生日'
    h[D(year, 3, _spring_equinox(year))] = '春分の日'
    h[D(year, 4, 29)] = '昭和の日'
    h[D(year, 5, 3)] = '憲法記念日'
    h[D(year, 5, 4)] = 'みどりの日'
    h[D(year, 5, 5)] = 'こどもの日'
    if year == 2020:
        h[D(2020, 7, 23)] = '海の日'
        h[D(2020, 7, 24)] = 'スポーツの日'
        h[D(2020, 8, 10)] = '山の日'
    elif year == 2021:
        h[D(2021, 7, 22)] = '海の日'
        h[D(2021, 7, 23)] = 'スポーツの日'
        h[D(2021, 8, 8)] = '山の日'
    else:
        h[_nth_monday(year, 7, 3)] = '海の日'
        h[D(year, 8, 11)] = '山の日'
        h[_nth_monday(year, 10, 2)] = 'スポーツの日'
    h[_nth_monday(year, 9, 3)] = '敬老の日'
    h[D(year, 9, _autumn_equinox(year))] = '秋分の日'
    h[D(year, 11, 3)] = '文化の日'
    h[D(year, 11, 23)] = '勤労感謝の日'

    # 国民の休日（祝日に挟まれた平日）
    base = sorted(h)
    for a, b in zip(base, base[1:]):
        if (b - a).days == 2:
            mid = a + datetime.timedelta(days=1)
            if mid.weekday() != 6 and mid not in h:
                h[mid] = '国民の休日'
    # 振替休日
    for d in sorted(list(h)):
        if d.weekday() == 6:
            n = d + datetime.timedelta(days=1)
            while n in h:
                n += datetime.timedelta(days=1)
            h[n] = '振替休日'
    return h


def holiday_name(d):
    return holidays_of_year(d.year).get(d)


def is_holiday(d):
    return d in holidays_of_year(d.year)

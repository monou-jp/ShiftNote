# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See the LICENSE file for details.
"""ShiftNote — スマホで出せるシフト希望 & シフト作成システム"""


def create_app():
    from .config import apply_timezone
    apply_timezone()
    from .web import app

    from . import views_auth, views_staff, views_admin  # noqa: F401  ルート登録
    return app

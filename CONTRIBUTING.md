# ShiftNote への貢献

ShiftNote に興味を持っていただきありがとうございます。不具合の報告、機能の提案、ドキュメントの改善、
プルリクエストのどれも歓迎します。

## はじめに：ライセンスと CLA

ShiftNote は **AGPL-3.0-or-later** と、ソースコードの公開を条件としない**商用ライセンス**の
デュアルライセンスで提供しています（[LICENSING.md](LICENSING.md)）。

そのため、プルリクエストを取り込む前に、[コントリビューターライセンス契約（CLA）](CLA.md) への同意をお願いしています。

- 貢献したコードの**著作権は貢献者に残ります**。
- 管理者（門王 / monou.jp）が、その貢献を AGPL 版と商用ライセンス版の両方に含めて提供することを許諾していただきます。
- 初めてプルリクエストを送ると、CLA ボットがコメントで案内します。内容を確認し、同意する場合は
  `I have read the CLA Document and I hereby sign the CLA` とコメントしてください。一度同意すれば次回からは不要です。
- 勤務先の業務として貢献する場合は、勤務先の許可を得てください（CLA 第5条）。
- 他のプロジェクトのコードを含める場合は、出典とライセンスをプルリクエストに明記してください。
  AGPL と商用ライセンスの両方で配布できるもの（MIT・BSD・Apache-2.0 など）に限ります。

誤字の修正など小さな変更でも、取り込むには CLA への同意が必要です。

## 不具合の報告・機能の提案

- [Issue](https://github.com/monou-jp/ShiftNote/issues) から、テンプレートに沿って書いてください。
- **脆弱性は公開の Issue に書かず、[SECURITY.md](SECURITY.md) の方法で非公開で報告してください。**
- 職員の氏名などの個人情報、`config.ini` のパスワード・秘密鍵、データベースファイルは貼り付けないでください。

## 開発環境

Python 3.9 以上が必要です。

```bash
git clone https://github.com/monou-jp/ShiftNote.git
cd ShiftNote
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

SHIFTNOTE_APP_DEMO=true python run.py --reload   # デモデータ入りで http://127.0.0.1:8080/
```

Windows（PowerShell）でデモモードにする場合は `$env:SHIFTNOTE_APP_DEMO = "true"; python run.py` です。

## プルリクエストの前に

```bash
python -m pytest     # テスト
flake8 .             # コードスタイル
```

- 1つのプルリクエストでは1つの目的の変更にしてください。大きな変更は、先に Issue で方針を相談していただけると助かります。
- 認証・権限・入力値の扱いを変える場合は、テストを追加してください（`tests/test_security.py` に例があります）。
- 新しいライブラリへの依存は、なるべく増やさない方針です（レンタルサーバの CGI や閉域網でも動くようにするため）。
  外部 CDN・Web フォントも使いません。
- 画面の文言は、IT に詳しくない職員にも分かる平易な日本語にしてください。
- 新しいソースファイルの先頭には次のヘッダを付けてください。

  ```python
  # SPDX-License-Identifier: AGPL-3.0-or-later
  # Copyright (C) 2026 門王 (monou.jp)
  ```

## コードの構成

| 場所 | 内容 |
|---|---|
| `app/web.py` | Bottle アプリ本体、URL 生成、セッション、CSRF、権限チェック、共通ヘッダ |
| `app/views_auth.py` | ログイン・初期設定・アカウント・iCalendar |
| `app/views_staff.py` | 職員向け画面（希望提出・シフト閲覧・休暇・交換） |
| `app/views_admin.py` | 管理画面（募集・シフト表・職員・マスタ・承認・設定） |
| `app/scheduler.py` | シフトの自動作成 |
| `app/models.py` | データベースのテーブル定義（Peewee / SQLite） |
| `app/presets.py` | 業種プリセット |
| `templates/` | 画面テンプレート（Jinja2、自動エスケープ有効） |
| `static/` | CSS・JavaScript（外部ライブラリなし） |
| `tests/` | テスト（pytest + WebTest） |

データベースのテーブルを変える場合は、`app/models.py` の `SCHEMA_VERSION` を上げ、`migrate()` に既存データの移行処理を追加してください。

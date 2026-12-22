# ShiftNote — スマホで出せるシフト希望と、シフト表づくり

[![CI](https://github.com/monou-jp/ShiftNote/actions/workflows/ci.yml/badge.svg)](https://github.com/monou-jp/ShiftNote/actions/workflows/ci.yml)
[![License: AGPL v3+](https://img.shields.io/badge/License-AGPL%20v3%2B-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)

病院・クリニック・介護施設、飲食店や一般企業の職員が、**自分の希望シフト（休み希望・出勤できる日・入りたい勤務）を
スマホや PC から提出**し、責任者がそれを見ながら**シフト表を作って公開する**までを一つにまとめた、
オープンソースの Web システムです。

- データベースサーバ不要（SQLite）・外部 CDN 不要で、**院内の閉域網やレンタルサーバ（CGI）でも動きます**
- ライセンス：**GNU AGPL v3.0 or later**（ソースコードの公開を条件としない商用ライセンスもあります → [LICENSING.md](LICENSING.md)）

| 希望の入力（スマホ） | ホーム（スマホ） | シフト表エディタ（PC） |
|---|---|---|
| ![希望の入力画面](docs/screenshots/request_mobile.png) | ![ホーム画面](docs/screenshots/home_mobile.png) | ![シフト表エディタ](docs/screenshots/board.png) |

<sub>画面はデモモードのものです（施設・職員はすべて架空のデータ）。シフト表は「自動で作成」を実行した直後で、赤枠は職員の休み希望の日です。</sub>

---

## できること

**職員（スマホ中心）**
- ぬりえ式カレンダーで希望を入力：ペン（休み希望／必ず休み／出勤できる／時間を指定／「夜勤がいい」など）を選んで日付をタップするだけ。
  曜日の見出しをタップするとその曜日をまとめて塗れます
- 「前回と同じ曜日パターン」をワンタップで反映。出勤したい日数・責任者への連絡も一緒に提出
- 締切までは何度でも修正可。下書き保存もできます
- 公開されたシフトを月カレンダー・部署全員の表で確認。勤務日数・時間・夜勤回数も表示
- iPhone／Google カレンダーへの自動反映（iCalendar 購読 URL）
- 休暇申請（終日・半休、年休の残日数表示）、勤務の交換・代行の依頼
- パスワードなしの**個人URL**でもログイン可（QR コード付き配布票を印刷できます）
- スマホのダークモードにも対応

**責任者・管理者（PC 中心）**
- 募集期間の作成（1か月・半月・週単位、部署ごと／全体）、締切、休み希望の上限日数
- 提出状況の一覧と、未提出者への催促
- **シフト表エディタ**：希望を重ねて表示しながらマウスでなぞって入力、キーボード操作、元に戻す、
  日ごとの人数過不足と、職員ごとの出勤日数・夜勤回数・時間・連勤のチェックをリアルタイム表示
- **自動作成（たたき台）**：必要人数・希望・職員ごとの条件（連勤上限・夜勤回数・最低/最大日数・最大時間・入れられる勤務）を守って割り当て。
  夜勤→明けのセットも自動
- 公開と通知、公開後の修正通知、印刷（A4 横・希望も併記可）、CSV 出力（Excel 対応）
- 職員の CSV 一括登録（UTF-8／Shift_JIS）、休暇の付与・承認、交換・代行の承認
- 勤務区分・部署・職種・必要人数（曜日別＋祝日）・休業日を自由に設定。日本の祝日は自動計算
- 操作ログ、DB バックアップのダウンロード、メール通知（任意）

**業種プリセット**：初期設定で「病院（病棟）」「クリニック」「介護施設」「飲食店」「一般企業・小売」から選ぶと、
勤務区分（日勤・夜勤／午前・午後／ランチ・ディナー など）と必要人数の初期値が入ります。
「部署」の呼び方（病棟・ユニット・店舗など）も変えられます。

---

## すぐに試す

Python 3.9 以上が必要です。

```bash
git clone https://github.com/monou-jp/ShiftNote.git
cd ShiftNote
pip install -r requirements.txt

# デモデータ入りで起動（macOS / Linux）
SHIFTNOTE_APP_DEMO=true SHIFTNOTE_APP_DATA_DIR=demo-data python run.py
# Windows（PowerShell）
#   $env:SHIFTNOTE_APP_DEMO = "true"; $env:SHIFTNOTE_APP_DATA_DIR = "demo-data"; python run.py
```

http://127.0.0.1:8080/ を開くと、ログイン画面に「職員として／責任者として／管理者として」のボタンが出ます
（デモのパスワードはすべて `demo1234`）。

Docker の場合は `docker compose up -d` で http://localhost:8080/ に起動します（こちらはデモではなく、初期設定画面から始まります）。

> デモモード（`SHIFTNOTE_APP_DEMO=true`）は誰でも管理者としてログインできる状態です。実際の運用では使わないでください。

## 設置する

| 方法 | 手順 |
|---|---|
| Docker | `docker compose up -d` |
| 院内・社内サーバ（Windows / Linux） | `pip install -r requirements.txt waitress` → `waitress-serve --listen=0.0.0.0:8080 wsgi:application` |
| レンタルサーバ・既存 Apache（CGI） | フォルダをアップロードし、`index.cgi` の 1 行目とパーミッションを調整 |

詳しい手順（HTTPS・リバースプロキシ・CGI の注意点・トラブルシューティング）は **[docs/install.md](docs/install.md)** を見てください。
設置したら最初に開いた画面で初期設定（施設名・業種・最初の管理者）を行います。

| ドキュメント | 内容 |
|---|---|
| [docs/install.md](docs/install.md) | インストールガイド |
| [docs/configuration.md](docs/configuration.md) | 設定リファレンス（`config.ini`・環境変数） |
| [docs/operations.md](docs/operations.md) | 運用（バックアップ・アップデート・cron・困ったとき） |
| [SECURITY.md](SECURITY.md) | 脆弱性の報告方法と、設置時のセキュリティチェックリスト |
| [CHANGELOG.md](CHANGELOG.md) | 変更履歴 |

---

## 使い方の流れ

1. **初期設定**：施設名・業種・最初の管理者を登録
2. **職員登録**：1人ずつ、または CSV で一括登録。パスワードを使わない職員には「個人URLの配布票」を印刷して渡します
3. **必要人数**：曜日ごと・勤務ごとに必要な人数を入力（特定日だけの変更はシフト表の下段をクリック）
4. **募集を始める**：期間・締切・休み希望の上限を決めて「受付中」に。対象の職員にお知らせが届きます
5. **職員が希望を提出**：スマホでペンを選んで日付をタップ → 提出
6. **締切 → シフト表を作る**：「自動で作成」でたたき台を作り、希望を見ながら手で調整して保存
7. **公開**：職員に通知され、各自のスマホで確定シフトを確認できます。交換・代行や休暇もここから

権限は3段階です。

| 権限 | できること |
|---|---|
| 職員 | 希望の提出、シフト閲覧、休暇申請、交換・代行 |
| 責任者 | 上記＋自分の部署の募集・シフト作成・「職員」権限の人の管理・承認（自分自身の申請は除く） |
| 管理者 | すべて（勤務区分・部署・施設の設定・全部署向けの募集・操作ログ・バックアップ） |

個人URLでログインした場合は、管理者・責任者でも管理画面には入れません（ID とパスワードでのログインが必要です）。

## 管理コマンド

```bash
python manage.py check                       # 設定・保存先の確認
python manage.py create-admin <ID> <氏名>    # 管理者を追加
python manage.py reset-password <ID>         # パスワードの再設定（管理者がログインできなくなったとき）
python manage.py backup [保存先]              # DB のバックアップ（30世代保持）
python manage.py remind --days 2             # 締切2日前までの未提出者にお知らせ・メール
python manage.py cleanup                     # 古いお知らせ・ログイン記録の整理
```

## 動作環境

- Python 3.9 以上
- ライブラリ：Bottle 0.13、Peewee 3.15 以上、Jinja2 3.0 以上（いずれも純 Python）
- データベース：SQLite（ファイル1つ。別途 DB サーバ不要）
- 外部 CDN・Web フォント・インターネット接続は不要です（JS・QR コード生成も同梱、文字は各端末の標準フォント）

## 開発に参加する

不具合の報告・機能の提案・プルリクエストを歓迎します。**[CONTRIBUTING.md](CONTRIBUTING.md)** を見てください。

```bash
pip install -r requirements-dev.txt
python -m pytest                                   # テスト
flake8 .                                           # コードスタイル
SHIFTNOTE_APP_DEMO=true python run.py --reload     # デモデータ入りの開発サーバ
```

プルリクエストを取り込むには、[コントリビューターライセンス契約（CLA）](CLA.md) への同意が必要です
（デュアルライセンスを続けるため。貢献部分の著作権は貢献者に残ります）。

ディレクトリ構成：

```
app/          アプリ本体（views_*.py が画面、scheduler.py が自動作成、presets.py が業種プリセット）
templates/    画面（Jinja2）
static/       CSS・JS（外部ライブラリなし）
data/         SQLite と秘密鍵（自動作成・Git 管理外）
docs/         ドキュメント・スクリーンショット
tests/        テスト（pytest）
index.cgi     CGI の入口      wsgi.py   WSGI の入口
run.py        開発・小規模用サーバ   manage.py 管理コマンド
```

## ライセンス

Copyright (C) 2026 門王 (monou.jp)

ShiftNote はフリーソフトウェアです。GNU Affero General Public License（バージョン 3、または（お好みで）それ以降のバージョン）の
条件のもとで再配布・改変できます。全文は [LICENSE](LICENSE) を見てください。

- 改変した ShiftNote をネットワーク越しに提供する場合は、利用者に改変後のソースコードを提供する必要があります（AGPL 第13条）。
- ソースコードの公開を条件としない**商用ライセンス**も有償で提供しています。詳しくは [LICENSING.md](LICENSING.md) を見てください。
- 同梱・依存する第三者のソフトウェアについては [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を見てください。

このプログラムは有用であることを願って頒布されますが、**一切の保証はありません**。
シフトの内容や労働時間が法令・就業規則に適合しているかは、利用者の責任で確認してください。

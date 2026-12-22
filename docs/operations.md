# 運用ガイド

## 管理コマンド

ShiftNote のフォルダで実行します（Docker の場合は `docker exec -it shiftnote python manage.py ...`）。

```bash
python manage.py check                        # 設定・保存先・タイムゾーンの確認
python manage.py create-admin <ID> <氏名>     # 管理者を追加（パスワードは対話入力）
python manage.py reset-password <ID>          # パスワードの再設定（管理者がログインできなくなったとき）
python manage.py backup [保存先] [--keep 30]  # DB のバックアップ（既定は data/backups/ に30世代）
python manage.py remind --days 2              # 締切2日前までの未提出者にお知らせ・メール
python manage.py cleanup [--days 365] [--audit]  # 古い既読のお知らせ・ログイン記録（・操作ログ）を削除
python manage.py demo-reset                   # デモデータの作り直し（デモモード用）
```

## バックアップ

データはすべて `data/shiftnote.sqlite3`（`[app] data_dir` で変更可）の1ファイルに入っています。

- **画面から**：管理 → 設定 →「データベースをダウンロード（バックアップ）」
- **コマンドで**：`python manage.py backup` で `data/backups/shiftnote_日時.sqlite3` が作られます（30世代を超えた古いものは自動削除）。
  動作中でも安全にコピーできます（SQLite のオンラインバックアップ機能を使用）。
- 秘密鍵 `data/secret.key` も一緒に保管してください。失うと、全員のログインが解除され、カレンダー購読URLが変わります（データは失われません）。

バックアップファイルには職員の個人情報やパスワードのハッシュが含まれます。保管場所のアクセス権に注意してください。

### 復元

1. ShiftNote を止めます（CGI の場合は不要）。
2. 今の `data/shiftnote.sqlite3` を別名で退避します。
3. バックアップファイルを `data/shiftnote.sqlite3` という名前でコピーします。
4. ShiftNote を起動します。

## 定期実行（cron）

常駐しない CGI でも、cron が使えれば締切前のリマインドなどを自動化できます。

```cron
# 毎朝9時：締切2日前までの未提出者にお知らせ
0 9 * * *  cd /path/to/shiftnote && python3 manage.py remind --days 2
# 毎日3時半：バックアップ
30 3 * * * cd /path/to/shiftnote && python3 manage.py backup
# 毎月1日：古いお知らせ・ログイン記録の整理
0 4 1 * *  cd /path/to/shiftnote && python3 manage.py cleanup
```

Windows ではタスクスケジューラで同じコマンドを登録してください。

## アップデート

1. **バックアップを取ります**（`python manage.py backup`）。
2. [CHANGELOG.md](../CHANGELOG.md) で変更点と注意事項を確認します。
3. 新しいファイルで置き換えます。
   - Git の場合：`git pull`
   - アップロードの場合：`config.ini`・`data/`・`lib/` 以外を上書き（`.htaccess` を書き換えている場合は、その変更も控えておく）
   - Docker の場合：`git pull && docker compose up -d --build`
4. `pip install -r requirements.txt` で依存ライブラリを更新します（CGI で `lib/` を使っている場合は作り直してアップロード）。
5. ShiftNote を再起動します（CGI の場合は不要）。データベースの更新が必要な場合は、起動時に自動で行われます。
6. ログインして画面が表示されること、`python manage.py check` で設定に問題がないことを確認します。

> **注意**：`config.ini`（設定）と `data/`（データベース・秘密鍵）は絶対に上書き・削除しないでください。
> 新しい版には含まれていないので通常は上書きされませんが、フォルダごと入れ替える場合は元に戻してください。

### CGI（レンタルサーバ）でのアップデート

`index.cgi` を上書きすると、設置時に行った次の調整が元に戻ります。アップロードのたびにやり直してください。

- **1行目の python のパス**：`#!/usr/bin/env python3` に戻るので、サーバの python3 のパスに書き直します。
- **パーミッション**：FTP でアップロードすると 644 などになることがあるので、**755**（サーバによっては 705）に設定し直します。
- **改行コード**：Windows のエディタで編集した場合は、改行コードが **LF** のままになっていることを確認します（CRLF だと動きません）。

どれかが抜けると 500 Internal Server Error になります（[install.md の「うまく動かないとき」](install.md#うまく動かないとき) も参照）。

### 削除されたファイルについて

上書きでは、新しい版で削除されたファイルが残ります。通常は動作に影響しませんが、気になる場合は
`config.ini`・`data/`・`lib/` 以外をいったん削除してから新しいファイルを置いてください。

## 職員が使えなくなったとき

| 状況 | 対応 |
|---|---|
| パスワードを忘れた | 責任者・管理者が職員の編集画面でパスワードを設定し直す |
| 個人URL（QRコード）をなくした・他人に知られた | 職員の編集画面で「URLを作り直す」→ 新しい配布票を印刷。古いURLは使えなくなります |
| スマホを紛失した | 職員の編集画面で「URLを作り直す」（パスワードでログインしていた場合はパスワードも変更）。どちらも既存のログインが解除されます |
| 退職した | 職員の編集画面で「在籍中」のチェックを外す。過去のシフトは残ります |
| 管理者全員がログインできない | サーバで `python manage.py reset-password <ID>`、または `python manage.py create-admin` |
| ログインの失敗でロックされた | `login_lock_minutes`（既定15分）待つ |

## 祝日について

日本の祝日は `app/holidays.py` で計算しています（ネット接続不要）。祝日法が改正された場合は ShiftNote を更新してください。
施設独自の休業日（年末年始・休診日など）は、管理 → 休業日 で登録できます。

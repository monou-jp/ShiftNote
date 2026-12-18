# 設定リファレンス

ShiftNote の設定は、次の順で読み込まれます（上ほど優先）。

1. 環境変数 `SHIFTNOTE_<セクション>_<キー>`（例：`SHIFTNOTE_APP_DEBUG=true`、`SHIFTNOTE_MAIL_SMTP_HOST=...`）
2. `config.ini`（プロジェクト直下。`config.sample.ini` をコピーして作ります）
   - 別の場所の設定ファイルを使う場合は、環境変数 `SHIFTNOTE_CONFIG` にパスを指定します
3. 既定値

施設名や「交換・代行を使うか」などの**運用上の設定**は、管理者が画面（管理 → 設定）から変更します。
ここで説明するのは、サーバに設置する人が決める設定です。

## [app]

| キー | 既定値 | 説明 |
|---|---|---|
| `name` | `ShiftNote` | 画面左上に出る製品名 |
| `data_dir` | `data` | SQLite データベース・秘密鍵・バックアップの保存先。相対パスはプロジェクト直下から。CGI の場合は公開ディレクトリの外を推奨 |
| `secret_key` | （空） | Cookie の署名に使う秘密鍵。空なら `data_dir/secret.key` に自動生成。**変えると全員ログアウトされ、カレンダー購読URLも変わります** |
| `base_path` | （空） | mod_rewrite で `index.cgi` を URL から省く場合や、リバースプロキシのサブディレクトリに置く場合の URL パス（例 `/shiftnote`） |
| `static_url` | （空） | CSS・JS を別の場所から配信する場合の URL |
| `timezone` | `Asia/Tokyo` | 締切や「今日」の判定に使うタイムゾーン（Linux / macOS で有効。Windows は OS の設定を使用） |
| `source_url` | （空＝公式リポジトリ） | 画面の「ソースコード」リンクの行き先。**改変して提供する場合は改変後のソースの URL に変えてください**（AGPL 第13条） |
| `debug` | `false` | `true` でエラーの詳細を画面に表示。本番では必ず `false` |
| `demo` | `false` | 公開デモモード。デモデータを自動で作り、誰でもワンクリックでログインできます。**実運用では絶対に `true` にしない** |
| `demo_reset_hours` | `24` | デモモードでデータを初期化する間隔（時間） |
| `sqlite_journal_mode` | `delete` | SQLite のジャーナル方式。NFS 上のレンタルサーバでは `delete` のまま。専用サーバなら `wal` で同時アクセスに強くなります |

## [security]

| キー | 既定値 | 説明 |
|---|---|---|
| `session_hours` | `12` | ID とパスワードでログインした場合の有効時間（時間） |
| `link_session_days` | `30` | 個人URLでログインした場合の有効期間（日） |
| `cookie_secure` | `auto` | Cookie の Secure 属性。`auto` は HTTPS で接続されたときだけ。リバースプロキシで HTTPS を終端するなら `true` |
| `login_max_failures` | `8` | この回数ログインに失敗すると、その ID を一時的にロック（同じ IP からはこの4倍まで） |
| `login_lock_minutes` | `15` | ロックする時間（分） |
| `trust_proxy` | `false` | `true` で `X-Forwarded-For` を接続元 IP として使う。リバースプロキシの後ろに置く場合だけ `true` |
| `setup_token` | （空） | 初期設定画面（最初の管理者の作成）で入力を求めるトークン。インターネットから見える場所に置くなら設定を推奨 |

## [mail]

メール通知を使う場合だけ設定します。使わなくても、画面上の「お知らせ」には通知が届きます。
職員は「アカウント」画面で自分のメールアドレスを登録すると、受付開始・締切前の催促・シフトの公開・申請の結果などをメールでも受け取れます。

| キー | 既定値 | 説明 |
|---|---|---|
| `enabled` | `false` | `true` でメールを送る |
| `smtp_host` / `smtp_port` | （空）/ `587` | SMTP サーバ |
| `smtp_user` / `smtp_password` | （空） | SMTP 認証。空なら認証しない |
| `smtp_starttls` | `true` | STARTTLS を使う（ポート 587） |
| `smtp_ssl` | `false` | SMTPS を使う（ポート 465） |
| `from_addr` | （空） | 送信元アドレス |
| `public_url` | （空） | メール本文・個人URL・カレンダー購読URLに使う URL の先頭（例 `https://shift.example.jp`、CGI なら `https://example.jp/shiftnote/index.cgi`）。空ならアクセスされた URL から作ります |

## 画面から変更する設定（管理 → 設定）

| 項目 | 説明 |
|---|---|
| 施設名・部署の呼び方 | 「病棟」「ユニット」「店舗」など |
| 週の始まり | 日曜始まり／月曜始まり |
| ログイン方法 | ID とパスワード／個人URL（パスワードなし）。管理者・責任者は常に ID とパスワードでログインできます |
| 交換・代行 | 使うか、成立に責任者の承認を必要とするか |
| 休暇申請 | 使うか |
| 部署全員のシフトを職員に見せるか | |

# インストールガイド

ShiftNote は Python で動く Web アプリです。データベースは SQLite（ファイル1つ）なので、
別途データベースサーバを用意する必要はありません。次のどれかの方法で設置できます。

| 方法 | 向いている場合 |
|---|---|
| [1. まず試す（自分の PC）](#1-まず試す自分の-pc) | どんなものか触ってみたい |
| [2. Docker](#2-docker) | Docker が使えるサーバ・NAS に置きたい |
| [3. 院内・社内サーバ（WSGI）](#3-院内社内サーバwsgi) | Windows / Linux のサーバに常駐させたい |
| [4. レンタルサーバ・既存の Apache（CGI）](#4-レンタルサーバ既存の-apachecgi) | Xserver・ロリポップなど、CGI が使えるレンタルサーバ |

どの方法でも、設置して最初にブラウザで開くと**初期設定画面**（施設名・業種・最初の管理者の登録）が出ます。

## 動作環境

- Python 3.9 以上（3.11 以上を推奨）
- ライブラリ：Bottle 0.13、Peewee 3.15 以上、Jinja2 3.0 以上（いずれも純 Python で、コンパイル不要）
- ブラウザ：最近の Chrome / Edge / Safari / Firefox（iPhone・Android のブラウザを含む）
- 外部 CDN・Web フォント・インターネット接続は不要です。院内の閉域網でも動きます

---

## 1. まず試す（自分の PC）

```bash
git clone https://github.com/monou-jp/ShiftNote.git
cd ShiftNote
python -m venv .venv
# macOS / Linux
. .venv/bin/activate
# Windows（PowerShell）
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python run.py
```

ブラウザで http://127.0.0.1:8080/ を開くと初期設定画面が出ます。

**デモデータ入りで試す**場合は、デモモードで起動します。病棟・職員・希望・公開済みのシフトなどが自動で作られ、
ログイン画面に「職員として／責任者として／管理者として」のワンクリックログインが出ます。

```bash
# macOS / Linux
SHIFTNOTE_APP_DEMO=true SHIFTNOTE_APP_DATA_DIR=demo-data python run.py
# Windows（PowerShell）
$env:SHIFTNOTE_APP_DEMO = "true"; $env:SHIFTNOTE_APP_DATA_DIR = "demo-data"; python run.py
```

> デモモードは**誰でも管理者としてログインできる**状態です。試用・公開デモ以外では使わないでください。
> 上の例のように `SHIFTNOTE_APP_DATA_DIR` で本番と別のフォルダを指定しておくと、データが混ざりません。

同じ LAN の他の PC やスマホから開く場合は `python run.py --host 0.0.0.0` として、`http://この PC の IP アドレス:8080/` を開きます。

---

## 2. Docker

```bash
git clone https://github.com/monou-jp/ShiftNote.git
cd ShiftNote
docker compose up -d
```

http://localhost:8080/ を開くと初期設定画面が出ます。データは `shiftnote-data` ボリューム（コンテナ内の `/data`）に保存されます。

Compose を使わない場合：

```bash
docker build -t shiftnote .
docker run -d --name shiftnote -p 8080:8080 -v shiftnote-data:/data \
  -e SHIFTNOTE_SECURITY_SETUP_TOKEN=ランダムな文字列 shiftnote
```

- 設定は環境変数 `SHIFTNOTE_<セクション>_<キー>` で渡します（[configuration.md](configuration.md)）。
  `config.ini` を使う場合は `-v /path/to/config.ini:/app/config.ini:ro` でマウントしてください。
- 管理コマンドは `docker exec -it shiftnote python manage.py <コマンド>` で実行できます。
- バックアップ：`docker exec shiftnote python manage.py backup` で `/data/backups/` に保存されます。
- インターネットに公開する場合は、前段に HTTPS のリバースプロキシを置いてください（[下記](#https-とリバースプロキシ)）。

---

## 3. 院内・社内サーバ（WSGI）

常駐する WSGI サーバで動かす方法です。CGI より速く、締切前のリマインドなども cron / タスクスケジューラで動かせます。

```bash
git clone https://github.com/monou-jp/ShiftNote.git /opt/shiftnote
cd /opt/shiftnote
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt waitress
cp config.sample.ini config.ini        # 必要なら編集
.venv/bin/python manage.py check       # 設定と保存先の確認
.venv/bin/waitress-serve --listen=0.0.0.0:8080 wsgi:application
```

- **Windows Server** でも同じ手順で動きます（waitress は Windows 対応）。常駐させるには
  [NSSM](https://nssm.cc/) などでサービスにします。
  例：`nssm install ShiftNote C:\shiftnote\.venv\Scripts\waitress-serve.exe --listen=0.0.0.0:8080 wsgi:application`
  （「Startup directory」に ShiftNote のフォルダを指定）
- **Linux** では gunicorn も使えます：`gunicorn -w 2 -b 127.0.0.1:8080 wsgi:application`
- 既存の **Apache + mod_wsgi** に載せる場合：`WSGIScriptAlias /shiftnote /opt/shiftnote/wsgi.py`

### systemd で常駐させる例（Linux）

`/etc/systemd/system/shiftnote.service`

```ini
[Unit]
Description=ShiftNote
After=network.target

[Service]
User=shiftnote
WorkingDirectory=/opt/shiftnote
ExecStart=/opt/shiftnote/.venv/bin/waitress-serve --listen=127.0.0.1:8080 --threads=8 wsgi:application
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo useradd --system --home /opt/shiftnote shiftnote
sudo chown -R shiftnote /opt/shiftnote/data
sudo systemctl enable --now shiftnote
```

### HTTPS とリバースプロキシ

院外（インターネット）から使う場合は、必ず HTTPS にしてください。nginx の例：

```nginx
server {
    listen 443 ssl;
    server_name shift.example.jp;
    # ssl_certificate / ssl_certificate_key は Let's Encrypt などで用意

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
}
```

このとき `config.ini` は次のようにします。

```ini
[security]
cookie_secure = true
trust_proxy = true

[mail]
public_url = https://shift.example.jp
```

サブディレクトリ（例 `https://example.jp/shiftnote/`）に置く場合は、プロキシで `SCRIPT_NAME` を渡すか、
`[app] base_path = /shiftnote` を設定してください。

---

## 4. レンタルサーバ・既存の Apache（CGI）

Xserver・ロリポップ・さくらのレンタルサーバなど、Python の CGI が使えるサーバで動きます。
（Apache 2.4 の `.htaccess` が使えることが前提です）

1. **必要なファイルだけをアップロード**します（例：`public_html/shiftnote/`）。
   `app/` `templates/` `static/` `data/` `index.cgi` `manage.py` `.htaccess` `config.sample.ini` と、
   作成した `config.ini`・`lib/`（下記）が必要です。`.git/` `.idea/` `tests/` `docs/` はアップロードしないでください。
2. **ライブラリを入れます**（どちらか）
   - サーバに SSH で入れる場合：`pip3 install --user -r requirements.txt`
   - pip が使えない場合：手元の PC で `pip install -t lib -r requirements.txt` を実行し、
     できた `lib/` フォルダごとアップロード（`index.cgi` が自動で読み込みます）。
     手元とサーバの Python のバージョンはなるべく揃えてください。
3. `index.cgi` の **1行目をサーバの python3 のパス**に合わせ、パーミッションを **755**（サーバによっては 705）にします。
   - 例）Xserver：`#!/usr/bin/python3`（バージョン指定する場合 `#!/usr/bin/python3.11` など）、ロリポップ：`#!/usr/local/bin/python3`
   - **改行コードは LF** のままにしてください（Windows のエディタで CRLF にすると 500 エラーになります）
4. `data/` フォルダに**書き込み権限**を付けます（例 707 または 755。サーバの方式によります）。
   可能なら `config.ini` の `[app] data_dir` で**公開ディレクトリの外**（例 `/home/ユーザー名/shiftnote-data`）を指定してください。
5. `config.ini` を作り、少なくとも次を設定します。

   ```ini
   [security]
   ; 初期設定画面を第三者に使われないように（設置後に初期設定画面で入力します）
   setup_token = 長いランダムな文字列
   ```

6. `https://example.jp/shiftnote/` を開くと初期設定画面が出ます。

同梱の `.htaccess` で、`config.ini`・`data/`・プログラム本体・ドットで始まるファイルは Web から読めないようにしています。
設置後、`https://example.jp/shiftnote/config.ini` や `https://example.jp/shiftnote/data/shiftnote.sqlite3` を開いて、
**403（または 404）になることを必ず確認してください。**

URL から `index.cgi` を省きたい場合は、`config.ini` に `base_path = /shiftnote` と書きます（mod_rewrite が必要）。

### CGI での注意点

- リクエストごとにプログラムが起動するため、WSGI より1画面あたり 0.1〜0.3 秒ほど遅くなります。数十人規模なら問題ありません。
- 常駐プロセスがないため、締切前の自動リマインドや定期バックアップは自動では動きません。
  cron が使えるサーバなら [operations.md](operations.md#定期実行cron) のように登録してください。
  （画面からの「未提出の人に催促する」やバックアップのダウンロードは CGI でも使えます）
- タイムゾーンは `[app] timezone`（既定 `Asia/Tokyo`）で日本時間になります。

### うまく動かないとき

| 症状 | 確認すること |
|---|---|
| 500 Internal Server Error | `index.cgi` の 1 行目のパス・パーミッション（755）・改行コード（LF）。サーバのエラーログ |
| ライブラリが見つからない（ModuleNotFoundError） | `lib/` のアップロード漏れ、手元とサーバの Python バージョンの違い |
| 初期設定のあと保存できない | `data/` の書き込み権限（`python3 manage.py check` で確認できます） |
| CSS が当たらない・リンク切れ | `base_path` の設定。mod_rewrite を使わない場合は `base_path` を空にする |

---

## 設置したら

1. 初期設定で施設名・業種・最初の管理者を登録します。
2. `python manage.py check` で設定を確認します。
3. [operations.md](operations.md) を見て、バックアップの方法を決めておきます。
4. [SECURITY.md](../SECURITY.md) のチェックリストを確認します。

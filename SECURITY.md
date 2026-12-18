# セキュリティポリシー

## 脆弱性の報告

ShiftNote は職員の氏名や勤務予定といった個人情報を扱います。脆弱性を見つけた場合は、
**公開の Issue やプルリクエストには書かず**、次の方法で非公開で報告してください。

- GitHub の [Private vulnerability reporting](https://github.com/monou-jp/ShiftNote/security/advisories/new)
  （リポジトリの「Security」タブ →「Report a vulnerability」）

報告には、影響を受けるバージョン、再現手順、想定される影響を書いていただけると助かります。
受け付けてから 7 日以内を目安に返信し、修正版の公開後に、ご希望があれば報告者としてお名前を記載します。

## サポート対象のバージョン

| バージョン | セキュリティ修正 |
|---|---|
| 2.x（最新） | ✅ |
| 1.x（旧 HospiShift） | ❌ 2.x への移行をお願いします |

## 設置する方へのチェックリスト

ShiftNote 自体の対策（下記）に加えて、設置環境で次の点を確認してください。
詳しくは [docs/install.md](docs/install.md) を見てください。

- [ ] **HTTPS で公開する**（パスワードや個人URLが盗聴されないように）。リバースプロキシで HTTPS を終端する場合は
      `[security] cookie_secure = true`
- [ ] インターネットから見える場所に設置する場合は、**`[security] setup_token` を設定してから**設置する
      （設置直後の初期設定画面を第三者に使われないように）。設置したらすぐに初期設定を済ませる
- [ ] `config.ini`・`data/` が Web から読めないことを確認する（`https://…/data/shiftnote.sqlite3` や
      `https://…/config.ini` を開いて 403/404 になること）。CGI の場合は `[app] data_dir` を公開ディレクトリの外にするのがより安全です
- [ ] `[app] debug = false`、`[app] demo = false`（デモモードは誰でも管理者としてログインできます）
- [ ] `python manage.py check` で設定を確認する
- [ ] バックアップを定期的に取り、バックアップファイルも厳重に保管する（パスワードのハッシュや個人情報を含みます）
- [ ] 個人URL（QRコード）の配布票は、本人以外の手に渡らないように配る。紛失した場合は職員の編集画面で「URLを作り直す」
- [ ] リバースプロキシの後ろで動かす場合は `[security] trust_proxy = true`（直接公開している場合は false のまま）

## ShiftNote の主なセキュリティ対策

- パスワードは PBKDF2-SHA256（ソルト付き・15万回）で保存。存在しない ID でも同じ時間をかけて照合
- セッションは HMAC 署名付き Cookie（HttpOnly・SameSite=Lax・HTTPS では Secure）。pickle は使いません。
  パスワード変更・アカウント無効化・「すべての端末からログアウト」で既存セッションを無効化
- すべての POST に CSRF トークン
- ログイン失敗の回数制限（ID ごと・IP ごと）
- テンプレートの自動エスケープ、`<script>` 内に埋め込む JSON のエスケープ
- Content-Security-Policy・X-Frame-Options・X-Content-Type-Options・Referrer-Policy ヘッダ
- 権限の分離：管理者／責任者（自部署の「職員」のみ管理可能・自分の申請は承認不可）／職員。
  個人URLでログインした場合は管理画面に入れません
- オープンリダイレクト対策、CSV 出力の数式インジェクション対策、メールヘッダインジェクション対策
- 操作ログ（監査ログ）
- 個人URL・カレンダー購読URLは推測困難なランダム値／HMAC。作り直すと古い URL は無効

## 既知の制限

- 二要素認証には対応していません。管理者アカウントには長く推測されにくいパスワードを使ってください。
- パスワードを忘れた場合のメールによる再設定機能はありません（管理者が画面から、または `python manage.py reset-password` で再設定します）。
- Content-Security-Policy は、互換性のため `script-src 'unsafe-inline'` を許可しています。

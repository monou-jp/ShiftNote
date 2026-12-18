# メンテナー向けメモ

リポジトリ管理者（門王 / monou.jp）向けの、GitHub での公開・運用の手順です。

## 最初のコミット（Windows から行う場合）

Windows の Git は実行権限を記録しないため、CGI・コマンドのファイルに実行権限を付けてからコミットします。

```bash
git add -A
git update-index --chmod=+x index.cgi manage.py run.py
git commit -m "Initial public release"
git remote add origin https://github.com/monou-jp/ShiftNote.git
git push -u origin main
```

## 初回公開時の GitHub 設定

1. **Actions の権限**：Settings → Actions → General → Workflow permissions を
   「Read and write permissions」にし、「Allow GitHub Actions to create and approve pull requests」をオンにします。
   （CLA ボットが同意の記録をコミットし、プルリクエストにコメントするため）
2. **CLA 署名の記録用ブランチ**：初回の CLA 同意時に `cla-signatures` ブランチが自動で作られます。
   このブランチは削除しないでください（同意の記録です）。必要なら Branch protection で削除を禁止します。
3. **main ブランチの保護**：Settings → Branches で `main` に Branch protection を設定し、
   「Require status checks to pass」で `CI / test` と `CLA / cla` を必須にします。
4. **脆弱性の非公開報告**：Settings → Code security → 「Private vulnerability reporting」を有効にします（SECURITY.md で案内しています）。
5. **Dependabot alerts** を有効にします（`.github/dependabot.yml` で更新の PR も来ます）。
6. About 欄に説明・トピック（`shift-scheduling` `japanese` `python` `bottle` `agpl` など）・ライセンス（AGPL-3.0）を設定します。

## CLA の運用

- `.github/workflows/cla.yml`（[contributor-assistant/github-action](https://github.com/contributor-assistant/github-action)）が、
  プルリクエストの全コミットの作成者に CLA への同意を求め、`cla-signatures` ブランチの `signatures/cla.json` に記録します。
- 管理者自身（`monou-jp`）と bot は対象外（allowlist）です。共同メンテナーを追加した場合も、その人に CLA に同意してもらってください。
- **CLA の本文を変更した場合**は、`CLA.md` のバージョンを上げ、`cla.yml` の `path-to-signatures` を
  `signatures/v2/cla.json` のように変えて、改めて同意を集めてください。
- 同意前のプルリクエストはマージしないでください（ステータスチェックで防げます）。
- 法人として貢献したいという相談があった場合は、組織としての同意書を個別に交わしてください。
- CLA・LICENSING.md の文面は一般的な内容をもとにしたものです。商用ライセンスの販売を始める前に、
  専門家（弁護士）による確認をおすすめします。

## リリース手順

1. `app/web.py` の `APP_VERSION` を更新します。
2. `CHANGELOG.md` に変更点を書きます（DB の変更がある場合は `app/models.py` の `SCHEMA_VERSION` と `migrate()` も）。
3. `python -m pytest` と `flake8 .` が通ることを確認します。
4. `git tag v2.x.y && git push --tags` し、GitHub の Releases でリリースノートを公開します。

## 商用ライセンス版について

商用ライセンス版も同じソースコードから提供できます（CLA により貢献部分も含めて再許諾できます）。
商用ライセンス版を提供する顧客向けには、画面の「ソースコード」リンクを `[app] source_url` で変更するか、
テンプレートから外してください（AGPL の義務を負わない利用者向けのため）。

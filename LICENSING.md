# ライセンスについて / Licensing

ShiftNote は**デュアルライセンス**で提供しています。

| | AGPL 版（無償） | 商用ライセンス版（有償） |
|---|---|---|
| ライセンス | [GNU Affero General Public License v3.0 or later](LICENSE) | 門王（monou.jp）との個別契約 |
| 費用 | 無料 | 有償（規模・用途に応じて見積もり） |
| 改変したソースコードの公開 | **必要**（下記参照） | 不要 |
| 自社製品・サービスへの組み込み | AGPL の条件を守れば可 | 可（ソースコードを非公開のまま） |

## AGPL 版を使う場合

社内・院内で ShiftNote を**そのまま**使う場合は、特別な手続きは要りません。無料でお使いください。

AGPL では、次の場合にソースコードの提供が必要になります。

- ShiftNote を**改変して**、ネットワーク越しに（Web サービスとして）他の人に使わせる場合
  → その利用者に、改変後の完全なソースコードを AGPL で入手できるようにする必要があります（第13条）。
  ShiftNote の画面には「ソースコード」へのリンクがあります。改変した場合は `config.ini` の
  `[app] source_url` を、改変後のソースコードを入手できる URL に変えてください。
- ShiftNote（改変の有無を問わず）を**配布する**場合
  → ソースコードと AGPL の全文を一緒に提供する必要があります。

職員（施設の従業員）に使わせることが「ネットワーク越しの利用」にあたるかどうかなど、
判断に迷う場合は、商用ライセンスの利用もご検討ください。

> ここでの説明は分かりやすさのための要約です。正確な条件は [LICENSE](LICENSE) の本文に従います。

## 商用ライセンス（ソースコードの公開を条件としないライセンス）

次のような場合は、有償の商用ライセンスを提供しています。

- 改変した ShiftNote を、ソースコードを公開せずに SaaS・クラウドサービスとして提供したい
- 自社のパッケージ製品や業務システムに組み込んで、ソースコードを開示せずに販売・納品したい
- 社内規程などにより AGPL のソフトウェアを利用できない

お問い合わせは、門王（monou.jp）の Web サイト https://monou.jp/ 、または GitHub の
[@monou-jp](https://github.com/monou-jp) までご連絡ください。

## 貢献（プルリクエスト）について

デュアルライセンスを続けるため、プルリクエストを送っていただく際には
[コントリビューターライセンス契約（CLA）](CLA.md) への同意をお願いしています。
貢献した部分の著作権は貢献者に残りますが、AGPL 版と商用ライセンス版の両方に含めて提供することを許諾していただきます。
詳しくは [CONTRIBUTING.md](CONTRIBUTING.md) を見てください。

## 同梱・依存するソフトウェア

ShiftNote が利用する第三者のソフトウェアとそのライセンスは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にまとめています。

---

## English summary

ShiftNote is dual-licensed:

- **AGPL-3.0-or-later** — free of charge. If you modify ShiftNote and let others use it over a network, you must
  offer them the complete corresponding source code of your modified version (Section 13). Set
  `[app] source_url` in `config.ini` to point to your modified source.
- **Commercial license** — for use without the AGPL's source code disclosure obligations (e.g. proprietary SaaS or
  embedding in closed-source products). Contact 門王 (monou.jp) via https://monou.jp/ or
  [@monou-jp](https://github.com/monou-jp) on GitHub.

Contributors are asked to sign the [Contributor License Agreement](CLA.md) so that contributions can be included in
both editions. Contributors keep the copyright in their contributions.

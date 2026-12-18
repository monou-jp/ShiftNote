# 第三者のソフトウェア / Third-party notices

## ShiftNote に含まれるもの

### QR コード生成（`static/js/qr.js`）

`static/js/qr.js` は、Project Nayuki の QR Code generator library の構成を参考に実装しています。

```
Copyright (c) Project Nayuki. (MIT License)
https://www.nayuki.io/page/qr-code-generator-library

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:
- The above copyright notice and this permission notice shall be included in
  all copies or substantial portions of the Software.
- The Software is provided "as is", without warranty of any kind, express or
  implied, including but not limited to the warranties of merchantability,
  fitness for a particular purpose and noninfringement. In no event shall the
  authors or copyright holders be liable for any claim, damages or other
  liability, whether in an action of contract, tort or otherwise, arising from,
  out of or in connection with the Software or the use or other dealings in the
  Software.
```

## 実行時に利用するライブラリ（requirements.txt）

ShiftNote のリポジトリには含まれていませんが、`pip install` で導入して利用します。
CGI 用に `lib/` フォルダへ同梱して配布する場合は、各ライブラリのライセンス表記も一緒に配布してください。

| ライブラリ | ライセンス | URL |
|---|---|---|
| Bottle | MIT | https://bottlepy.org/ |
| Peewee | MIT | https://github.com/coleifer/peewee |
| Jinja2 | BSD-3-Clause | https://palletsprojects.com/p/jinja/ |
| MarkupSafe（Jinja2 の依存） | BSD-3-Clause | https://palletsprojects.com/p/markupsafe/ |
| waitress（任意・WSGI サーバ） | ZPL-2.1 | https://github.com/Pylons/waitress |

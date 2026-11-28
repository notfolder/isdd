---
name: isdd-ext-zscaler
description: >
  isdd の追加スキル（環境情報）の見本。開発用のマシンが Zscaler などの TLS 検査つきプロキシの内側にあるときに、
  isdd-spec と isdd-build が技術制約・接続テスト・依存の導入・コンテナのビルドで守ることをまとめる。
  isdd-spec と isdd-build が開始時に読む。単独で「Zscaler 環境の証明書の設定を確かめて」と頼まれたときにも使う。
license: MIT
metadata:
  isdd-ext: environment
  version: "v0.1.0"
---

# isdd-ext-zscaler — TLS 検査つきプロキシの内側で開発するときの環境情報（見本）

isdd の追加スキルの見本。組織に固有の値（証明書ファイルの置き場所、社内のホスト名）は書いていない。
使うときは、このフォルダを isdd のスキルと同じ置き場所へ複製し、組織に合わせて書き足す（書き足したものは組織の中だけで配る）。

## 適用条件

- このスキルを入れたマシンは、外向きの HTTPS 通信が TLS 検査つきプロキシ（Zscaler）を通るものとして扱う。
- 確かめ方: 環境変数 `ISDD_CA_BUNDLE` が設定されていて、指すファイルが読めること（`test -r "$ISDD_CA_BUNDLE"`）。値やファイルの中身は成果物に書かない。
- `ISDD_CA_BUNDLE` が未設定なら、ユーザーに「組織のルート証明書を含む CA バンドル（標準の CA に組織のルート証明書を足した PEM ファイル）の場所を、環境変数 `ISDD_CA_BUNDLE` に設定してください」と依頼する。組織のルート証明書だけのファイルを指すと、検査を通らない通信が失敗するので、標準の CA も含むバンドルにする。

## 技術制約

要件定義書の「1-1. 技術制約」に、次を書く。

- 開発と CI の外向き通信は TLS 検査つきプロキシを通る。独自の信頼ストアを持つ道具（Node.js、Python、Git、コンテナのビルド）には、組織の CA バンドルを渡す設定が要る。
- CA バンドルの場所は環境変数 `ISDD_CA_BUNDLE` で受け取る。証明書ファイルをリポジトリに入れない。
- TLS の検証を切る設定（`NODE_TLS_REJECT_UNAUTHORIZED=0`、`git config http.sslVerify false`、`pip --trusted-host` など）は使わない。

## 接続テストと調査のときにすること

- 使い捨ての実行環境を作るときは、依存を入れる前に、下の「実装とテストのときにすること」の環境変数を同じシェルで設定する。
- 接続テストが証明書のエラー（`CERTIFICATE_VERIFY_FAILED`、`self signed certificate in certificate chain`、`unable to get local issuer certificate`）で失敗したら、連携先の不具合と判定せず、CA バンドルの設定を確かめる。設定しても失敗するなら、エラーの文をユーザーに報告して止まる。

## 設計に反映すること

- コンテナで動かす設計では、イメージのビルド時に CA バンドルを受け取る方法（ビルドの秘密情報として渡す、またはビルド用の引数でファイルを渡して OS の信頼ストアに入れる）を、第 2 章のシステム構成と第 9 章の運用設計に書く。証明書をイメージの層やリポジトリに固定で入れるかどうかは、組織の決まりに従う（分からなければユーザーに聞く）。
- 本番の配備先がプロキシの外にあるなら、この設定を開発と CI だけに効かせ、本番の設定と分けて書く。

## 実装とテストのときにすること

依存の導入、コンテナのビルド、E2E の実行の前に、同じシェルで次を設定する（値は `ISDD_CA_BUNDLE` から渡し、ファイルの場所を直接書かない）。

| 道具 | 設定 |
|---|---|
| Node.js、npm | `export NODE_EXTRA_CA_CERTS="$ISDD_CA_BUNDLE"` |
| Python（requests） | `export REQUESTS_CA_BUNDLE="$ISDD_CA_BUNDLE"`、`export SSL_CERT_FILE="$ISDD_CA_BUNDLE"` |
| pip | `export PIP_CERT="$ISDD_CA_BUNDLE"` |
| Git | `git -c http.sslCAInfo="$ISDD_CA_BUNDLE" …`（利用者の全体設定は書き換えない） |
| コンテナのビルド | CA バンドルをビルドに渡し、イメージの中で OS の信頼ストアを更新する（Debian 系なら `update-ca-certificates`） |

- 設定しても通らないときは、TLS の検証を切って回避せず、エラーの文を報告して止まる。
- 上の表は道具ごとの一般的な設定で、版によって変わる。使う前に、その道具の公式文書で今の書き方を確かめる。

## 出典と確認日

確認日: 2026-11-28（検索結果の要約で確かめた。各道具の公式文書の今の版とは突き合わせていない）

- Zscaler の開発環境向け解説: https://www.zscaler.com/blogs/product-insights/ssl-inspection-developer-environments-unlock-advanced-threat-protection
- Zscaler ヘルプ（アプリ別の信頼ストアへの証明書の追加）: https://help.zscaler.com/unified/adding-custom-certificate-application-specific-trust-store
- Docker の Zscaler ガイド: https://docs.docker.com/guides/zscaler/

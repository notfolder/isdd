---
name: isdd-ext-example-sales-settings
description: >
  isdd の追加スキル（組織の設定）の見本。架空の「例示株式会社」営業部の設定値と用語集で、
  全社の設定（isdd-ext-example-settings）を親として、読み手と issue の作り方を上書きする。
  isdd-spec、isdd-build ほか isdd のスキルが、開始時に設定値と用語の説明を読む。
license: MIT
metadata:
  isdd-ext: settings
  parent: isdd-ext-example-settings
  version: "v0.1.0"
---

# isdd-ext-example-sales-settings — 例示株式会社 営業部の設定（見本）

isdd の組織の設定スキルの見本（部の段）。会社名・部署名・用語はすべて架空のもの。
使うときは、このフォルダを複製せず、isdd-settings で自分の組織の設定スキルを作る（親の設定スキルで固定された値を聞かずに済ませるため）。

## 対象の組織

- 例示株式会社の営業部（全社の下の段）。親は `isdd-ext-example-settings`（全社）。
- 全社で固定された値（`workflow`、`gitlab.url`）は、ここでは変えない。
- 書いていない設定は、全社の値を使う。

## 設定値

| 設定名 | 値 | 固定 | 理由 |
|---|---|---|---|
| `reader` | `非IT技術者` | いいえ | 営業部では、業務の担当者が isdd の問いに答えるため。用語と背景の説明を足す |
| `issue.create` | `manual` | いいえ | 営業部では、案件の issue を部の担当者が先に作って番号を伝えるため |

## 用語集

| 用語 | 説明 |
|---|---|
| 商談 | 営業部で、受注の見込みがある取引先とのやり取りを、受注か失注が決まるまで 1 件として扱う単位 |
| 見積番号 | 営業部が取引先に出す見積書に付ける番号。基幹台帳の契約と結び付けるのに使う |

## 変更の記録

| 版 | 日付 | 変えたこと |
|---|---|---|
| v0.1.0 | 2026-11-29 | 見本として作った |

---
name: isdd-ext-acme-settings
description: >
  isdd の追加スキル（組織の設定）。評価用の架空の組織「例示株式会社」の設定値と用語集。
  isdd のスキルが開始時に isdd_settings.py で読む。
license: MIT
metadata:
  isdd-ext: settings
  version: "v0.1.0"
---

# isdd-ext-acme-settings — 評価用の組織の設定

## 対象の組織

評価用の架空の組織。

## 設定値

| 設定名 | 値 | 固定 | 理由 |
|---|---|---|---|
| `workflow` | `gitlab` | はい | 全社で GitLab を使う |
| `gitlab.url` | `https://gitlab.example.com` | はい | 全社の GitLab |
| `pr.create` | `no` | いいえ | 評価用。マージリクエストは人が作る |
| `issue.create` | `manual` | いいえ | 評価用。issue は人が作る |

## 用語集

無し

## 変更の記録

| 版 | 日付 | 変えたこと |
|---|---|---|
| v0.1.0 | 2026-11-29 | 評価用に作った |

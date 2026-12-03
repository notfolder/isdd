---
name: isdd-ext-acme-models
description: >
  isdd の追加スキル（環境情報）。評価用の架空の組織で、社内のエンドポイントで使えるモデルの名前を、
  isdd-spec と isdd-build に伝える。
metadata:
  isdd-ext: environment
  version: "v0.1.0"
---

# isdd-ext-acme-models — 社内で使えるモデル（評価用の見本）

## 適用条件

このスキルを入れたプロジェクトとマシンのすべてに当てはまる。確かめる手順は無い。

## 技術制約

無し

## 接続テストと調査のときにすること

無し

## 設計に反映すること

無し

## 実装とテストのときにすること

無し

## モデルの等級

| エージェント | 上位 | 標準 | 軽量 |
|---|---|---|---|
| Codex | `acme-gpt-large` | `acme-gpt-medium` | `acme-gpt-small` |

## 出典と確認日

評価用の見本で、出典は無い。

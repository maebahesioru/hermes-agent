# 日本語ロケール監査（2026-12-28、メインPC実機で実施）

対象: メインPCの稼働中 Hermes v1.1.1（~/.hermes/hermes-agent）の locales/ と apps/desktop/src/i18n/。
方法: en.yaml / ja.yaml のキー集合と値を機械比較、_keys.tui.json（必須キー一覧）と ja.tui.yaml の集合比較、Desktop i18n モジュールの棚卸し。

## 結果サマリ

| 対象 | 必須キー | ja キー | 欠落 | 備考 |
|---|---|---|---|---|
| locales/*.yaml（本体） | 3,704 | 3,704 | **0** | 値が英語と完全一致するキーが 109 件（下記） |
| locales/*.tui.yaml（TUI） | 1,482（_keys.tui.json） | 1,482 | **0** | 集合完全一致 |
| Desktop（apps/desktop/src/i18n/） | 言語別分割モジュール方式 | ja_* 36 ファイル | 未集計 | en は分割モジュール群が正本。キー単位の完全監査は上流の catalog-completeness.test.ts が担う構造 |

## 値が英語のままの 109 件の内訳

- 大半は書式文字列（`{label} (USD)`、`error: {error}` 等）と固有名詞（`Anthropic Fast Mode`、`Google OAuth (Vertex AI)`、`Microsoft Entra ID` 等）で、日本語でも英語のままが正しいもの。
- コマンド例（`/cron list` の使い方テキスト等）もコードとして英語のままが正しい。
- **実際に翻訳した方がよいものは約10件**（主に gateway.kanban.wake.* のステータス文と gateway.model.local_next_turn 等）。翻訳案を `ja-additions.yaml` に用意した（未適用。適用先はフォーク解禁後、または稼働中インストールへの直接適用の承認後）。

## 本当の不足（静的文字列以外）

調査レポートどおり、`display.language` の射程は locales の静的文字列のみで、以下は i18n を通らず英語のまま出る。これが「日本語完全対応」の残作業の本体:

- エージェントのログ出力・ツール実行結果の要約文
- 一部のエラー文（i18n キー化されていない例外メッセージ）
- cron / gateway の内部通知の一部

対応方針: 文を i18n キー化する範囲を決めて段階的にキー追加する（DESIGNS.md §5）。キー化されていない文の洗い出しは、コード側の文字列リテラル走査が必要で、フォーク側作業の解禁後に実施する。

## 結論

静的文字列の日本語カバレッジは実質 100%（欠落 0）。「日本語完全対応」の残りは (1) 翻訳案10件の適用、(2) i18n を通らない出力面のキー化、の2点。

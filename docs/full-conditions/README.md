# Hermes Agent 全条件フォーク — 計画・設計ドキュメント

`maebahesioru/hermes-agent` フォークで「全条件」（BYOK、単一セッション連投並列、
OAuth MCP 連携、実ブラウザ拡張、先回りチェック＋暇時質問、Ideas UI、
アニメーション付きアバター、日本語完全対応、Android/Web/Desktop、
Irodori-TTS＋Whisper 通話、専用メール/電話、画像・動画生成、
SKILL.md 自動保存・自己改善、DeepSeek キャッシュ/ローカル LLM）を
実装するための計画文書置き場。

| ファイル | 内容 |
|---|---|
| INVENTORY.md | 上流 hermes-agent の棚卸し（条件ごとの充足状況の実コード確認） |
| ROADMAP.md | フェーズ計画と受け入れ条件 |
| DESIGNS.md | 未充足条件の設計（連投並列、通話、専用メール/電話ほか） |
| JA-LOCALE-AUDIT.md | 日本語ロケール監査結果（第1フェーズ） |
| EMAIL-SETUP.md | 専用メールアドレス設定手順（上流 email-platform プラグイン土台） |
| ja-additions.yaml | 日本語翻訳案（locales/ja.yaml へ適用済みの記録） |

## 実装の置き場

- Irodori-TTS プロバイダ: `plugins/irodori-tts/`
- 実ブラウザ拡張プロトタイプ: `plugins/browser-relay/`（拡張＋ローカルリレー＋stdio MCP サーバー）

進捗台帳はフォーク外（運用側）で管理している。

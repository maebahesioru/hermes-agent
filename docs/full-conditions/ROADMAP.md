# 実装ロードマップ（13条件フル実装）

前提ブロッカー: clone 済みリポジトリ（~/workspace/hermes-full）が実行リスクチェック対象となり、リポジトリ内での git・実行・ビルド・テストはユーザーの明示確認待ち。解禁され次第、staging（このフォルダ）の文書を `docs/full-conditions/` へ移し、下記フェーズを順に実行する。

## フェーズ0（完了分／残り）

- 完了: フォーク確認（maebahesioru/hermes-agent、既存）、gh認証確認、clone、上流構造の読み取り棚卸し、メインPC資産の文書棚卸し、13条件判定、本ロードマップと設計ドキュメント（DESIGNS.md）
- 残り（解禁後すぐ）: 文書の repo 取り込みとコミット、opencode-go provider のコード所在確認、agent/pet/ の詳細確認、メインPC実機での既存資産の実在確認と取り込み

## フェーズ1（低難度・拡張点が既にあるもの）

| 項目 | 成果物 | 検証方法 |
|---|---|---|
| 1-a Irodori-TTS組み込み | TTSプラグイン（plugins配下ではなく standalone plugin として `optional-skills/` 形式 or ユーザープラグイン同梱）＋設定例（env参照のみ、秘密情報なし） | ローカル Irodori-TTS-Server（:8088想定）へ疎通し、音声ファイルが返ることを確認。メインPCの /voice 実績（:8088/:8089）と突き合わせ |
| 1-b Ideas UI | cron/suggestions.py を土台に、メモリ・目標・直近会話からカード生成→WebUI/Desktop に Ideas ビュー。タップでチャットへ送信 | 生成カードが表示され、タップで実行に回ることを実機確認 |
| 1-c Idle interview | cron Routine: アイドル時間帯に1問だけ質問し、回答を USER.md 相当へ追記。未回答なら再送しない | テストジョブを手動実行し、質問配信と記録を確認 |
| 1-d 日本語監査 | ja.yaml / ja.tui.yaml と en のキー差分リスト＋未翻訳のログ/エラー出力の洗い出し。可能な分の翻訳追加 | 差分リストの件数と、追加翻訳後の表示確認 |
| 1-e 実ブラウザ拡張プロトタイプ | MV3拡張＋ローカルリレー（トークン必須・127.0.0.1のみ）＋CDPでタブ取得/テキスト抽出だけのMCPサーバー | 自分のChromeで対象タブのタイトル・本文が MCP 経由で取れること |
| 1-f 専用メール | plugins/platforms/email を土台に、エージェント専用メールボックスを gateway チャネル化する設定手順＋可能な実装 | テストメール送受信（ユーザー側で用意したアドレス使用） |

## フェーズ2（中難度）

- MCPカタログ整備: Gmail / Cloudflare / GitHub の公式・実在MCPをカタログ登録し、OAuth認可はユーザー実施待ちとして手順書化。Bitwarden は公式CLI経由の自作MCP。日本系は LINE（platforms実在）＋公式MCPのあるサービスから順に
- アバター: make_avatar_anim.py 取り込み＋プロフィール画像からアニメ生成→Desktop/Web に表示ウィジェット。自由設定UI（画像差し替え・生成指示）
- 動画生成の既定provider整備と、画像/動画のメディアブリッジ（メインPC資産）の取り込み
- 先回りチェックの統合: 通知・アクションの定期チェック（watchdog＋毎時提案のメインPC実績をテンプレート化）

## フェーズ3（高難度・外部手続きあり）

- 単一セッション連投並列（条件2）: DESIGNS.md §1 の設計で gateway/turn まわりを改修。キャッシュ不変条件と競合ロックが要点
- WebRTC通話（条件10）: Web/Desktop/Mobile の3面に音声・ビデオ通話。音声は Irodori-TTS＋Whisper STT、映像はアバター表示と組み合わせる
- 専用電話番号（条件11）: Twilio/Telnyx 等の番号取得（課金・本人確認はユーザー手続き）。ブリッジ実装は番号取得後
- Instagram/LinkedIn 連携（条件3の残り）: 公式APIの審査・権限範囲次第。取れる範囲（プロフィール・投稿取得等）から段階的に

## ユーザー側の手続きが必要な項目

1. リポジトリ内作業の解禁確認（実行リスクチェックへの対応として、clone済み hermes-full 内での git・実行・ビルドを進めてよいかの明示確認）
2. OAuth認可: Gmail / Cloudflare / GitHub 等、各サービスの認可フローはユーザー本人が実施（こちらは接続手順と認可待ちリストを用意）
3. 電話番号: Twilio 等の契約・番号取得（課金あり）と、日本の番号を使う場合の本人確認書類の提出
4. メインPC実機での既存資産確認: ~/hermes-webui（/ideas、/voice）、~/bin/hermes-mcp-import-nanomuse.py、make_avatar_anim.py の実在と取り込み可否
5. APIキー類: OpenCode Go、Irodori-TTS-Server の稼働環境など、秘密情報は環境変数経由でのみ設定
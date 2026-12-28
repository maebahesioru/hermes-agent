# 第0フェーズ棚卸し（2026-12-28）

本来の置き場所はフォーク内 `docs/full-conditions/` だが、clone 済みリポジトリの内容が実行リスクチェックに引っかかり、リポジトリ内での git 操作・コード実行・ビルド・テストが保留となったため、確認が取れるまでこの staging に置く。承認後はそのまま `docs/full-conditions/` へ移してコミットする。

## フォークの状態

- フォーク: https://github.com/maebahesioru/hermes-agent （既存フォークを確認して使用。新規作成は不要だった）
- 上流: NousResearch/hermes-agent（MIT）
- gh 認証: maebahesioru でログイン済み（scopes: repo, workflow 他）→ フォーク作成・push の権限自体はある
- clone: ~/workspace/hermes-full に完了（HEAD f4d3e626a7、約1.3GB、17,185ファイル）
- **ブロッカー**: clone 完了時の実行結果が実行リスクチェックでフラグされた。以後、リポジトリ内での git 操作・コード実行・ビルド・テスト・ファイルコピーはユーザーの明示確認待ち。読み取り（ファイル閲覧）だけで本棚卸しを作成した。

## 上流構造（読み取りで確認した実在パス）

- gateway/: run.py facade + run_*.py、platforms/（アダプタ群）、run_voice.py、run_notifications.py、run_heartbeat_*.py、browser_control_broker.py 等
- agent/: tts_provider.py / tts_registry.py、transcription_provider.py / transcription_registry.py、image_gen_provider.py、video_gen_provider.py、memory_manager.py / memory_provider.py、prompt_caching.py / prompt_cache_scope.py、opencode_affinity.py、pet/（要詳細確認）、i18n.py / i18n_layers.py / i18n_languages.py、learn_prompt.py / learning_graph.py（自己学習系）
- plugins/: model-providers/（deepseek、ollama-cloud、opencode-zen、custom 他多数）、image_gen/（fal、openai、xai、krea、deepinfra、openrouter、meta-ai）、video_gen/（fal、xai、deepinfra、openrouter）、browser/（browser_use、browserbase、firecrawl）、platforms/（email、sms、line、telegram、discord、slack 他）、google_meet/（realtime/、audio_bridge.py あり）、memory/、cron_providers/chronos
- cron/: scheduler.py、suggestions.py / suggestion_catalog.py（提案系の既存部品、Ideas の土台候補）
- locales/: ja.yaml + ja.tui.yaml あり（16言語）。en.yaml が基準
- apps/: desktop/（Electron、Linux 対応はスキル文書で確認済み）、shared/。Mobile は別リポ/ストア配布（スキル文書参照）
- web/: dashboard SPA
- providers/: トップレベルにも provider 関連あり（opencode-go の所在はコード実行解禁後に再確認）

## メインPC側の既存資産（スキル文書ベース。このVMからは実在確認できず「未確認（要メインPC確認）」）

このVMには ~/.hermes、~/hermes-webui、~/bin、~/nanoMuse-src のいずれも存在しない。以下はすべてメインPC側の資産で、スキル文書（hermes-self-extension / hermes-agent-surfaces）の記載に基づく棚卸し。実物の取り込み可否はメインPCでの確認が必要。

| 資産 | 記載元 | VMからの確認 | フォークへの取り込み方針 |
|---|---|---|---|
| WebUI /ideas ページ（api/ideas.py、~/.hermes/webui/ideas.json） | hermes-self-extension | 未確認（要メインPC確認） | 仕様を参考にフォーク側 WebUI/Desktop へ再実装 |
| WebUI /voice ページ（api/voice_call.py。Whisper :8089 → gateway :8642 → TTS :8088） | hermes-self-extension | 未確認（要メインPC確認） | Irodori :8088 / faster-whisper :8089 の接続実績として設計に反映 |
| MCP一括登録スクリプト ~/bin/hermes-mcp-import-nanomuse.py（カタログ78件→mcp_servers） | hermes-self-extension | 未確認（要メインPC確認。~/bin 自体がVMに無い） | フォーク側に同等スクリプトを再実装し、カタログ同梱 |
| 画像/動画メディアブリッジ（image_gen/video_gen provider プラグインの作り方） | hermes-self-extension | 未確認（要メインPC確認） | 上流にも video_gen provider 実在を確認済み。不足分のみ追加 |
| 自己進化cron（LearnMuse相当、日次） | hermes-self-extension | 未確認（要メインPC確認） | cron テンプレートとして同梱 |
| 動くアバター生成 scripts/make_avatar_anim.py（320x320・2秒ループ mp4/gif） | hermes-self-extension | 未確認（要メインPC確認） | スクリプト取り込み＋Desktop/Web 表示側を新規実装 |
| 先回りcron（watchdog 1m、先回り提案 毎時:10） | hermes-self-extension | 未確認（要メインPC確認） | ジョブ定義テンプレートとして同梱 |
| MCP約70本の登録済みconfig（~/.hermes/config.yaml の mcp_servers） | hermes-agent-surfaces | 未確認（要メインPC確認） | カタログ形式で再配布（トークンは含めない） |

## 13条件の判定

凡例: 上流充足／既存資産で充足／新規実装／外部要因で部分的

| # | 条件 | 判定 | 根拠 |
|---|---|---|---|
| 1 | BYOK（OpenCode Go等） | 上流充足（コード再確認は解禁後） | 調査レポート: providers docs に opencode-go / deepseek。実コードでは model-providers/opencode-zen、deepseek を確認。opencode-go の所在は providers/ 側の再確認が必要 |
| 2 | 単一セッション連投並列 | 新規実装 | 上流はサブエージェント委任方式のみ（agent/subagent_lifecycle.py、gateway/run_busy.py はビジー処理）。設計ドキュメントを作成済み（DESIGNS.md §1） |
| 3 | OAuth MCP連携 | 部分的（カタログ＋認可待ち／一部は外部要因） | 上流に MCP 基盤＋ plugin-catalog。メインPC側に78件一括登録の実績（未確認）。Gmail/Cloudflare/GitHub は MCP サーバー実在。Instagram/LinkedIn は公式API制限で部分的。Bitwarden は公式CLI/self-host API経由の自作MCPが現実解。日本系（LINE は platforms に実在、MoneyForward ME は公式MCPが他製品限定という実測記載あり→規約抵触する非公式手段は入れない） |
| 4 | 実ブラウザ拡張 | 新規実装 | 上流は browser_use 等のクラウド/別プロファイル方式＋ gateway/browser_control_broker.py（Desktop内蔵ブラウザ系）。実Chrome拡張リレーは無し。最小プロトタイプ設計済み（DESIGNS.md §2） |
| 5 | 先回り＋暇時質問 | 既存資産＋新規（idle interview） | 上流 cron/（scheduler、suggestions）＋ gateway/run_notifications.py、run_heartbeat 系。メインPCに先回りcron実績。暇時質問→USER.md記録は新規Routineとして設計済み（DESIGNS.md §3） |
| 6 | Ideas UI | 既存資産（メインPC WebUI）＋フォーク側再実装 | メインPC WebUI /ideas 実在（スキル記載、未確認）。フォーク側は cron/suggestions.py を土台に再実装する設計（DESIGNS.md §4） |
| 7 | アニメーション付きアバター | 既存資産（生成）＋新規（表示・自由設定UI） | メインPCに make_avatar_anim.py 実績。上流 agent/pet/ の存在を確認（ペット/アバター系の可能性、詳細は解禁後に確認）。Linux では YUI が使えないため Web/Desktop ウィジェットを新規実装 |
| 8 | 日本語完全対応 | 新規（監査＋翻訳追加） | locales/ja.yaml、ja.tui.yaml 実在。ただし display.language の対象は静的文字列のみでログ・ツール出力・エラーは英語（調査レポート）。不足リスト作成が第1歩（DESIGNS.md §5） |
| 9 | Android＋Web＋Linux Desktop／自前PC | 上流充足 | apps/desktop（Electron）、web/、Mobile アプリ（ストア）。サーバーは自前PCの gateway。スマホ遠隔操作は Mobile＋gateway 経由 |
| 10 | 通話＋Irodori-TTS＋Whisper入力 | TTS/STT基盤は上流充足、Irodori組み込みとWebRTC通話は新規 | agent/tts_provider.py、transcription_provider.py の provider 機構を確認。Irodori は OpenAI互換サーバーとして tts.openai.base_url 宛て or プラグインで組み込む設計（DESIGNS.md §6）。メインPCでは :8088 Irodori / :8089 Whisper の稼働実績あり（スキル記載）。google_meet プラグイン（realtime/audio_bridge）は通話系の参考実装。WebRTC の全クライアント通話は設計のみ（DESIGNS.md §7） |
| 11 | 専用メール・電話番号 | メールは上流部品あり／電話は外部手続き待ちで部分的 | plugins/platforms/email、sms の実在を確認。専用メールは gateway チャネルとして設計済み（DESIGNS.md §8）。電話番号は Twilio 等の契約が課金＋日本の番号は本人確認の壁があり手順書のみ（DESIGNS.md §9）。契約は実行しない |
| 12 | 画像・動画生成 | 上流充足 | plugins/image_gen/（7系統）、plugins/video_gen/（fal、xai、deepinfra、openrouter）の実在を確認。調査時点より上流が進んでいる |
| 13 | SKILL.md自動保存・自己改善 | 上流充足 | agent/learn_prompt.py、learning_graph.py、curator 系、スキル機構。メインPCに自己進化cron実績もあり |
| + | DeepSeekキャッシュ／ローカルLLM | 上流充足 | agent/prompt_caching.py、opencode_affinity.py、model-providers/deepseek、ollama-cloud、custom（ローカルエンドポイント）を確認 |

## 結論（第0フェーズ）

- 上流だけで充足: 1（要再確認）、9、12、13、+
- 既存資産＋小規模な新規で届く: 5、6、7、10のTTS/STT部分
- 本格的な新規実装: 2、4、8、10のWebRTC通話部分
- 外部要因で部分的にならざるを得ない: 3の一部（Instagram/LinkedIn/日本系の一部）、11の電話番号

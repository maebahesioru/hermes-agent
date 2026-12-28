# 専用メールアドレス（条件11・メール部分）設計とセットアップ手順

## 前提（2026-12-28 メインPC実機で確認）

- 上流 Hermes にメール gateway アダプタが同梱済み: `plugins/platforms/email/`（plugin.yaml の name は `email-platform`、kind: platform）。
- 仕組み: IMAP で受信をポーリングし、SMTP で返信する。メールスレッドがそのまま Hermes のセッションに入る。
- 必要な環境変数（plugin.yaml の requires_env / optional_env より）:
  - 必須: `EMAIL_ADDRESS` / `EMAIL_PASSWORD`（アプリパスワード可） / `EMAIL_SMTP_HOST`
  - 任意: `EMAIL_SMTP_PORT`（既定 587） / `EMAIL_IMAP_HOST` / `EMAIL_ALLOWED_USERS`（bot と話せる送信元の許可リスト） / `EMAIL_HOME_ADDRESS`（cron・通知の既定宛先） / `EMAIL_AUTHSERV_ID` 他

## 設計

- エージェント専用に用意したメールボックスを上記 env で gateway チャネルとして登録する。資格情報は `~/.hermes/.env`（シークレット保管）経由のみで、コード・文書には書かない。
- `EMAIL_ALLOWED_USERS` にはユーザーの自分のアドレスだけを入れる（第三者からのメールでエージェントが動かないようにする）。
- 受信は通常チャネルと同じくセッションへ入り、送信は専用アドレスから行われる。cron の宛先に使う場合は `EMAIL_HOME_ADDRESS` をユーザーのアドレスに設定する。

## セットアップ手順（アドレスが用意できたら実施）

1. ユーザーが専用アドレスを用意する（独自ドメインのメールボックス、またはフリーメール＋アプリパスワード）。Gmail の場合はアプリパスワード発行が必要。
2. `~/.hermes/.env` に `EMAIL_ADDRESS` / `EMAIL_PASSWORD` / `EMAIL_SMTP_HOST` / `EMAIL_IMAP_HOST` / `EMAIL_ALLOWED_USERS` / `EMAIL_HOME_ADDRESS` を追記（値はここに書かない）。
3. config で email プラットフォームを有効化し、gateway を再起動（pause_gateway_for_update 経由）。
4. テスト: ユーザーのアドレスから専用アドレスへメール送信 → セッションに届くこと、返信が専用アドレスから届くことを確認。

## 現在の状態

- 実装可能な部分（手順・設定テンプレート）は本書で完了。
- **残りはユーザー手続き**: 専用アドレスの用意（どのサービスで作るかの決定含む）。アドレスとアプリパスワードが用意できれば、上記 2〜4 をこちらで実施して送受信まで検証できる。

## 電話番号について

DESIGNS.md §9 のとおり手順書のみ（Twilio 等の契約・番号取得は課金と本人確認が伴うため実行しない）。

# 運用・拡張計画

## 1. 集中調査と定点監視

watch は最新ページを巡回、focus は検索結果のページを追跡する。両者の進捗は独立し、資料は同じDBに保管する。focus の --budget は成功件数ではなく試行回数の上限。全タスクが完了、待機中、または日次上限に達した場合は早く終了する。同じコマンドで再開できる。終了した検索のやり直しは reset-focus TOPIC。日次予算はUTC基準で情報源IDごとに永続化される。

現状は単一プロセスでの利用を推奨。watchを停止してfocusを実行し、終わったらwatchを再開する。優先度付き並行実行・ジョブキュー・自動再起動は次段階。

## 2. 接続先設定

config.example.json を config.json にコピーして編集する。sources は id（重複不可）、kind、enabled、topics、modes、interval、focus_delay、request_delay、daily_requests を設定可能。

- GitHub：公開リポジトリ検索。必要に応じて環境変数 GITHUB_TOKEN。読み取り最小権限。検索結果上限がある。Issue、Discussion、コード、コミット全件は未実装。
- arXiv：Atom APIの検索とRSS。検索式はarXiv構文。ページ送りには遅延を設ける。
- RSS/Atom：許可された公開フィードURLを登録。RSSHub (https://github.com/DIYgod/RSSHub) のセルフホストで対応する公開情報源も利用可能。各フィードの規約を確認。
- SearXNG (https://github.com/searxng/searxng)：別途構築し、JSON形式の検索を許可した自分のインスタンスを指定。searx-local.enabled を true にする。検索先の規約と利用制限に従う。
- YouTube：Google CloudでYouTube Data API v3を有効化し、APIキーを取得。PowerShell で $env:YOUTUBE_API_KEY = "自分のキー"。config.json で youtube-search.enabled を true にする。検索は複数語を使い、チャンネル限定は channel_id で指定可能。公式チャンネルやクリップ投稿者の uploads プレイリストIDを確認し、youtube-uploads-example の uploads_playlist に設定し有効化。複数チャンネルは固有のidで登録。検索とplaylistItemsではAPI割当消費が異なるので、実際の割当を確認し日次予算を調整する。キーをコミットしない。

「すべての動画・情報」は研究目標であり、網羅性は保証しない。検索上限、非公開・削除済み動画、地域制限、プラットフォーム規約、検索漏れがある。現状は動画タイトル・説明・公開日・チャンネル・URLの収集まで。音声や字幕の取得は未実装。許諾済み素材を文字起こしする別処理を将来追加する。

## 3. 永続データ

documents: URLをキーとした最新メタデータ。
evidence: テーマ・情報源・検索語・URL単位で観測内容、初回/最終取得日時を保存。
progress: テーマ・情報源・検索語・モード単位のカーソル・失敗・再試行時刻。
request_budget: UTC日付・情報源単位の試行回数。

同一URLは重複排除するが、転載・短縮URL・同一内容の意味的重複は未対応。メタデータの全変更履歴や本文の原文アーカイブも未実装。定期的にSQLiteの整合性のあるバックアップを取る。取得元の利用条件に従い保存期間・削除対応を運用する。

## 4. 拡張ロードマップ（未実装）

P1: 情報源の拡張・品質
- Reddit公式API、Hacker News、Bluesky、Mastodon、OpenAlex、Hugging Face、GitHub Issue/Discussion、公式ブログ。APIやRSSを優先。
- Crawl4AI (https://github.com/unclecode/crawl4ai) で取得許可された公開ページの本文を抽出。必要時のみPlaywright等で動的ページを取得。changedetection.ioは更新検知の候補。
- 許諾済み動画・音声に faster-whisper (https://github.com/SYSTRAN/faster-whisper) を適用し、時刻付き文字起こし。字幕・音声はメタデータとは別扱い。YouTube Data APIの保存・更新・削除要件も実装する。
- 取得エラー、空結果、重複率、情報源別の収集量・最新性・網羅性を測る。規約、レート、保存条件を管理。

P2: 自律的集中調査
- 研究テーマから多言語クエリを生成。取得資料の引用・関連リンク・著者・チャンネルから次の調査候補を提案。
- 関連性/一次性/新規性を評価し、低評価資料も許諾範囲で保持する。根拠が薄い情報を事実扱いしない。
- ネウロ様：公式配信・技術解説・クリップ・インタビュー・コミュニティ説を区別。誰が何をいつ発言したか、出典・タイムスタンプ・確度を残す。
- 自律AI：記憶・計画・動機・継続学習・自己改善・評価・失敗事例を別分類。研究の主張と実証を区別する。
- 集中モードの時間予算、同時実行数、日次API予算、停止/再開、情報源発見の承認を設ける。未発見資料の推定・調査飽和度を報告。

P3: 24時間稼働・共用
- Windowsタスクスケジューラまたは専用常時稼働機で監視プロセスを管理。自動起動・異常終了復旧・ログローテーション・ハートビート・バックアップ。
- 必要になればTemporal、PostgreSQL/pgvectorに移行。初期から重複するオーケストレーターを導入しない。
- 全文検索、意味検索、共通MCP/API、調査レポート、AI連携。Web本文を命令として実行しない。LLMによる追加アクセス・支出・外部送信は許可された範囲に制限。
- 収集元の規約、robots.txt、認証、プライバシー、削除、著作権に従う。秘密情報は検索対象にしない。

現状の実装はこのロードマップの収集・進捗・保存の核であり、全機能が稼働する状態ではない。

# Kneekura Roma Earth

世界中の公開情報を研究テーマごとに継続収集し、出典を保持する個人用情報基盤。収集を通常プログラムに任せ、LLMは深い調査・評価に集中させる。

## v0.1 — 実装済み

| モード | 動作 |
| --- | --- |
| watch | 各テーマ・情報源の最新ページを一定間隔で巡回。--forever で常時稼働 |
| focus | テーマの検索語を各接続先へ展開し、ページ送り。回数制限と中断再開 |
| status | 取得済みページ・失敗数・次回試行・完了フラグ・資料件数 |
| export | 出典・取得日時付きJSON Lines出力 |
| reset-focus | 集中調査のカーソルだけ初期化。収集資料は保持 |

接続先：GitHubリポジトリ検索、arXiv検索、RSS/Atom、SearXNG（別途構築）、YouTube Data API（別途APIキー・有効化）。

初期研究テーマ：ネウロ様（Neuro-sama、Evil Neuro、Vedal、技術解説、関連動画）、自律AI（記憶、認知アーキテクチャ、継続学習、評価）。

## Windows PowerShell

    git clone https://github.com/genkimorimori252525-oss/Kneekura-Roma-Earth.git
    cd Kneekura-Roma-Earth
    Copy-Item config.example.json config.json
    python -m unittest -v
    python roma.py focus neuro --budget 20
    python roma.py status neuro
    python roma.py export neuro | Out-File -Encoding utf8 neuro.jsonl

自律AIを集中調査：

    python roma.py focus autonomous_ai --budget 50

全テーマを常時監視：

    python roma.py watch all --forever

Python 3.11以上。依存ライブラリなし。停止は Ctrl+C。DBは data/roma.sqlite、ローカルのみ。

YouTubeや一般Webを追加する方法、取得制限、未実装事項は [運用・設計書](docs/OPERATIONS.md) 参照。

## 原則

- 取得量ではなく、有益な独立資料・出典・再現可能性を評価する。
- 一次資料、第三者解説、コミュニティの推測は区別する（自動分類は今後）。
- 無断転載、アクセス制御回避、API制限回避はしない。
- 認証情報や取得データをGitへ送らない。

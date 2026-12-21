# dopa_studyio 設計書

[first_order.md](./first_order.md) で示した「身につけたい内容だけが流れてくる YouTube / X もどき」の設計。

- 最終更新: 2026-12-12
- 対象: v1（2026-12-24 のアドベントカレンダー記事までに動かすもの）と、その先のロードマップ
- 判断の根拠になった調査（料金、モデル比較、サービスの制約、著作権の整理など）は [research_notes.md](./research_notes.md) にまとめている

---

## 1. 目的と前提

### 1.1 目的

スワイプするだけでコンテンツが流れてくるサービスから離れられない自分が、それと同じ手軽さで業務に必要な知識を身につけられるようにする。
「勉強しよう」という意思決定をせずに、ベッドで寝転がってスマホを眺めているだけで、アップロードした技術書の中身が少しずつ頭に入る状態を目指す。

### 1.2 設計の基本方針

- **勉強させるのではなく、面白がらせる。** 書籍の章構成をそのままなぞらず、「意外な事実」「問題提起」「実務 Tips」「クイズ」などの思わず読みたくなる切り口に再構成する。
- **書籍本文を外部の LLM API に送らない。** 正規に入手した PDF を個人学習のためだけに使う前提で、LLM は自分の AWS アカウント内でホストするオープンウェイトモデルに限る（著作権・利用規約上のリスクを下げるため）。
- **LLM には設計図（構造化 JSON）だけを作らせ、描画は決定論的なコードが担う。** LLM に画面座標や ffmpeg コマンドを書かせない。
- **原典を追跡できるようにする。** 生成物にはすべて参照ページを紐づけ、「原典に明記」「原典から推論」「LLM の補足」を区別する。
- **自分専用・シングルテナント。** OSS として公開するが、利用者はそれぞれ自分の AWS アカウントにデプロイする。

### 1.3 公開方針

- コード: Apache-2.0。README に「利用者自身が権利を持つ・許諾を得た・法令上認められる範囲の文書を対象とする」旨の利用方針を明記する（ライセンスに追加の制限は課さない）。
- 依存先の Remotion は独自ライセンス（個人・小規模組織は無料）。README で自作コードのライセンスと区別して明記する。
- 実在の書籍の PDF、抽出テキスト、生成物はリポジトリにも記事にも含めない。動作確認・記事のデモには `samples/` の自作教材だけを使う。

---

## 2. スコープ

### 2.1 v1 必達（12/24 まで）

1. 資料アップロード＆管理画面から PDF をアップロードできる
2. GPU 上の LLM で、その資料から X 風の投稿を一括生成する
3. タイムライン画面（X もどき）で投稿を読み、いいね・ブックマーク・興味なしを付けられる

### 2.2 v1 できれば（12/24 に間に合えば）

4. 動画画面（YouTube もどき）で、VOICEVOX 音声と Remotion Player によるショートを縦スワイプで再生できる

ショートが間に合わなくても、記事は「X もどき編」として成立させる。

### 2.3 v1 でやらないこと

- アップロード資料以外の情報源（RSS、arXiv、Bluesky など）
- その場での LLM 推論（投稿への質問・深掘りチャット）
- 図の解釈、スキャン PDF の OCR
- プッシュ通知
- マルチユーザー機能

### 2.4 コンテンツの実装順

| 順 | 種類 | 概要 |
|---|---|---|
| ① | X 風投稿 | テキストのみ。フィード体験と推薦を最も安く検証できる |
| ② | ショート | 縦型 30〜60 秒、キャラクター 2 人の掛け合い |
| ③ | ゆっくり解説・クイズ動画 | 10〜20 分。寝る前に聞き流せる長さ |
| ④ | 講義動画 | 板書型 |

②〜④ は同じ中間表現（エピソード JSON）とレンダラー部品を共有する。

---

## 3. 画面構成

スマホを最優先にした PWA。画面下部に 3 つのタブを置く。

- ホーム画面に追加すると、ネイティブのアプリと同じようにアイコンから起動し、ブラウザの枠なし（standalone）で開く。
  アプリは 1 つにまとめ、起動するとタイムラインを開く。マニフェストは `web/app/manifest.ts`、アイコンは `web/scripts/make_icons.py` で描く。
- Service Worker は置かない（オフラインでの利用は v1 の範囲外。インストールにも要らない）。

| タブ | 画面 | v1 の内容 |
|---|---|---|
| タイムライン | X もどき | 投稿の無限スクロール。投稿詳細（詳しい解説・原文抜粋・参照ページ）。クイズ投稿はタップで答えを表示 |
| 動画 | YouTube もどき | ショートの縦スワイプフィード（「できれば」の範囲） |
| 資料 | アップロード＆管理 | PDF アップロード、資料一覧、ジョブ進捗、削除、再生成 |

### 3.1 タイムライン

- 投稿者は**資料ごとの仮想アカウント**（例: 「📘 ○○本bot」）。アイコンは書名から自動生成する。
- 各投稿に「書名・p.123」を表示する。投稿詳細で原文を開くと、元になったチャンクの**原文抜粋**を表示し、LLM の言い換えが正しいかその場で確かめられる（原文抜粋は長いので、最初は畳んでおく）。PDF 本体はブラウザに配信しない。
- 操作: いいね、ブックマーク、興味なし（明示的な操作）。
- 表示時間、詳細を開いたかどうかは記録だけする（v1 の並び順には使わない）。

### 3.2 資料管理

- PDF を選ぶと、ブラウザから S3 へ署名付き URL で直接アップロードする。
- 資料ごとにジョブの状態（解析中 / GPU 起動待ち / 生成中 n/m 件 / 音声生成中 / 完了 / 失敗）を表示する。画面は数秒おきに DB を確認して更新する。
- 削除すると、その資料の S3 のファイル（PDF・図・音声）と、チャンク・図・知識項目・投稿・ショート・操作履歴（DB の行）をまとめて消す。
- 再生成すると、生成物を置き換える（古い投稿に付いていた操作履歴は引き継がない）。

---

## 4. 全体アーキテクチャ

リージョンはすべて東京（ap-northeast-1）。

```mermaid
flowchart TB
  subgraph Client["スマホ / PC（PWA）"]
    UI["Next.js UI<br/>タイムライン・動画・資料"]
    RP["Remotion Player"]
  end

  subgraph Amplify["Amplify Gen 3"]
    WEB["Next.js（App Router）<br/>サーバールート"]
    AUTH["組み込みサインイン"]
    DB[("Postgres<br/>RLS + Data API")]
  end

  subgraph CDK["CDK スタック（DopaStudyio）"]
    S3[("S3<br/>PDF・図・音声・モデル重み・素材")]
    EB["EventBridge"]
    SFN["Step Functions"]
    PARSE["解析タスク<br/>Fargate"]
    GEN["生成タスク<br/>ECS Managed Instances（g6.xlarge / L4 ほか）<br/>vLLM + ワーカー"]
    TTS["音声タスク<br/>Fargate + VOICEVOX"]
    STAT["状態更新 Lambda"]
  end

  subgraph Bootstrap["CDK の bootstrap スタック（CDKToolkit）"]
    ECR[("ECR<br/>パイプラインのワーカー<br/>（cdk deploy がビルドして push）")]
  end

  HUB[("Docker Hub<br/>vLLM・VOICEVOX Engine")]

  UI -- "サインイン" --> AUTH
  UI -- "読み書き（RLS）" --> DB
  UI -- "署名付き URL の要求" --> WEB
  WEB -- "s3 統合" --> S3
  UI -- "PDF を直接 PUT / 素材を GET" --> S3
  S3 -- "Object Created" --> EB --> SFN
  SFN --> PARSE --> GEN --> TTS
  SFN --> STAT
  PARSE & GEN & TTS & STAT -- "Data API（service_role / SigV4）" --> DB
  PARSE & GEN & TTS <--> S3
  STAT -- "削除された資料のファイルを消す" --> S3
  ECR -- "イメージの pull" --> PARSE & GEN & TTS
  HUB -- "イメージの pull（vLLM）" --> GEN
  HUB -- "イメージの pull（VOICEVOX）" --> TTS
  RP --- UI
```

### 4.1 役割分担

| 担当 | 技術 | 理由 |
|---|---|---|
| Web・DB・認証 | Amplify Gen 3 | 使ってみたい。Web・Postgres・サインインをまとめて提供してくれる |
| 処理基盤 | CDK（TypeScript） | Amplify Gen 3 にはファイルストレージ、バックグラウンド処理、長時間処理がない（サーバー処理は 60 秒でタイムアウト、リクエストボディは 6 MB まで） |

### 4.2 Amplify と CDK のつなぎ方

1. **Web → S3**: Next.js のサーバールートが Amplify の `s3` 統合（CDK で作った既存バケットを接続）を使い、署名付き URL を発行する。ブラウザは PDF を S3 へ直接 PUT する（6 MB 制限を避けるため）。図・音声・立ち絵などの取得用 URL も同じ仕組みで発行する。
2. **S3 → パイプライン**: `materials/{material_id}/source.pdf` の Object Created イベントを EventBridge のルールで Step Functions に渡す。Amplify の `custom` 統合（環境の権限を `full` モードに広げる必要がある）は使わない。
3. **パイプライン → DB**: Gen 3 の Data API を `service_role`（SigV4 署名）で呼び、結果を書き込む。`service_role` は RLS を迂回するので、書き込む行の `owner_id` はパイプライン側で明示する。

---

## 5. 認証

- Amplify Gen 3 の組み込みサインインを使う（Cognito は使わない）。
- メール＋パスワードでサインインする。
- 新規登録は `amplify.jsonc` の `backend.auth.emailAndPassword.disableSignUp: true` で閉じる。自分のアカウントは `mise run user` で作る（初回は `mise run deploy` の中で作る）。
- `appName` を設定する。

---

## 6. データ設計

### 6.1 Postgres（`public` スキーマ）

すべてのテーブルに `owner_id`（`auth.uid()`）を持たせ、RLS は「本人の行だけ」の単純なポリシーにする。シングルテナントでも Gen 3 は RLS が前提のため。

| テーブル | 主な列 | 備考 |
|---|---|---|
| `materials` | id, owner_id, title, author, s3_key, page_count, status, account_name, account_avatar_seed, created_at | 資料 = 仮想アカウント |
| `jobs` | id, material_id, kind(`parse`/`generate`/`tts`), status, progress_done, progress_total, sfn_execution_arn, error, started_at, finished_at | 進捗表示の元 |
| `chunks` | id, material_id, seq, toc_path, page_start, page_end, text | しおり単位。原文抜粋の表示元 |
| `figures` | id, material_id, page, bbox, kind(`raster`/`vector`), original_s3_key, preview_s3_key, caption_candidate | v1 では使わず保存だけする |
| `knowledge_items` | id, material_id, chunk_id, summary, importance, source_type(`explicit`/`inferred`/`supplemental`), page_refs, topics | 投稿とショートの元 |
| `posts` | id, material_id, knowledge_item_id, style(`surprise`/`question`/`tips`/`quiz`), body, detail, quiz(jsonb), page_refs, generation_id, created_at | `detail` は事前に生成しておく詳しい解説 |
| `post_reactions` | id, post_id, kind(`like`/`bookmark`/`not_interested`), created_at | (post_id, kind) で一意 |
| `post_impressions` | id, post_id, shown_at, dwell_ms, expanded | 暗黙の行動ログ。v1 では既読の判定にだけ使う（投稿ごとにまとめたビュー `seen_posts` を読む） |
| `shorts` | id, material_id, knowledge_item_id, generation_id, episode(jsonb), audio_s3_key, timeline(jsonb), duration_seconds | 「できれば」の範囲 |

- 削除は `materials` からの `ON DELETE CASCADE` で一括削除する。
  - その前に、サーバールート（`DELETE /api/materials/{id}/files`）が S3 の `materials/{material_id}/` を消す（ブラウザからは S3 を消せない）。ファイルを先に消すのは、途中で失敗しても資料の行が残り、削除をやり直せるようにするため。
  - 処理中に削除すると、パイプラインはそのあとも図や音声を書くことがある。これはパイプラインから呼ぶ Lambda（7.1）が、呼ばれたときに資料の行がなくなっていたら消す。実行の最後にも呼び、最後に書かれた分もそこで消す。
- 再生成は `generation_id` を新しくして生成し直し、完了したら古い世代を削除する。

### 6.2 S3 レイアウト

```text
s3://<bucket>/
├── materials/{material_id}/
│   ├── source.pdf
│   ├── figures/{figure_id}.{png|jpg|pdf}   # 埋め込み画像は元の形式、ベクター図は切り出した PDF
│   ├── figures/{figure_id}.preview.png     # ベクター図の表示・LLM 用プレビュー
│   └── shorts/{short_id}/audio.wav
├── models/{model_name}/                    # LLM の重み
└── assets/characters/                      # 立ち絵（mise run characters が置く。§9）
```

バケットは非公開。ブラウザからは署名付き URL でしかアクセスさせない。

### 6.3 型の共有

Web（TypeScript）とパイプライン（Python）の間でやり取りする JSON（知識項目、投稿、エピソードなど）は `schemas/` の JSON Schema を正とする。Python 側は Pydantic のモデル、TypeScript 側は生成した型で共有する。vLLM の構造化出力にも同じスキーマを渡す。

---

## 7. 生成パイプライン

### 7.1 Step Functions のフロー

```mermaid
flowchart LR
  A(["S3 Object Created"]) --> R["ReadKey（Pass）<br/>資料の id を取り出す"]
  R --> P["解析タスク<br/>Fargate<br/>タイムアウト 30 分"]
  P --> MG["MarkGenerating（Lambda）<br/>状態: 生成中"]
  MG --> G["生成タスク<br/>ECS MI / GPU<br/>タイムアウト 3 時間"]
  G --> T["音声タスク<br/>Fargate + VOICEVOX<br/>タイムアウト 1 時間"]
  T --> CU["CleanUpIfDeleted（Lambda）<br/>削除されていたら片付ける"]
  CU --> DONE(["完了（Succeed）"])
  G -. "Catch" .-> FS{"起動できなかった<br/>（回数が残っている）?"}
  FS -- "Yes" --> W["WaitToRelaunch（Wait）<br/>待ってから起動し直す"]
  W --> G
  FS -- "No" --> MF["MarkFailed（Lambda）<br/>状態: 失敗"]
  P & MG & T & CU -. "Catch" .-> MF
  MF --> FAIL(["失敗（Fail）"])
```

draw.io 版は [step-functions-flow.drawio](step-functions-flow.drawio)。

- 各タスクは `ecs:runTask.sync` で起動する。生成タスクは `LaunchType` ではなく `CapacityProviderStrategy` で Managed Instances のキャパシティプロバイダーを指定する。
- 状態の書き込みは、基本的にタスク自身が行う（開始・進捗（n/m 件）・完了・タスク内で起きた失敗）。資料を「解析中」にするのも解析タスク自身。Lambda が書くのは、タスク自身には書けないものだけ。
  - 生成タスクを起動する前に、資料を「生成中」にする（GPU の起動を待つあいだも「解析中」のままにしないため）。
  - タスクが起動できなかった・途中で落ちた・時間切れで止められたときに、資料を「失敗」に、実行中のまま残ったジョブを失敗にする。その段階のジョブをタスクがまだ作っていなければ、理由を画面に出すために失敗のジョブを作る。前の世代の投稿が表示されている資料は「完了」に戻す。
  - 呼ばれたときに資料の行がなくなっていたら（処理中に削除された）、状態は書かず、S3 の `materials/{material_id}/` を消す。成功した実行でもこれを行うために、音声タスクのあとに CleanUpIfDeleted を呼ぶ。資料はすでに音声タスクが「完了」にしているので、状態は渡さず、片付けだけをさせる。
- `runTask.sync` は、コンテナが 0 以外の終了コードで止まったときも、タスクが起動できなかったときも、ステートを `States.TaskFailed` で失敗させる。どちらも Catch で拾う。
- GPU の在庫切れで生成タスクが起動できないとき（停止の理由が `TaskFailedToStart`）は、待ってから起動し直す（14 章の「容量不足」）。エラー名では 0 以外の終了コードと見分けられないので、Retry ではなく、Catch のあとの Choice で停止の理由を見る。
- 解析を GPU から切り離しているので、壊れた PDF のときは GPU の起動（10〜15 分）を待たずにすぐ失敗がわかる。

### 7.2 解析タスク（Fargate / CPU）

- PyMuPDF でページごとのテキストを取り出し、PDF のしおり（目次）に沿ってチャンクに分ける。しおりのない PDF は一定ページ数で区切る。
- コードブロックはテキストとして残す。スキャン PDF（テキストを取り出せないもの）は失敗として扱う。
- 図を取り出す（v1 では解釈しないが、将来のために保存する）。
  - **埋め込み画像**（スクリーンショット・写真）: 元の形式のまま取り出す。
  - **ベクター図**（構成図・グラフ）: 描画命令が集まっている領域を検出し、その領域を 1 ページの PDF に切り出して原本とする（線も文字もベクターのまま残る）。あわせて表示用・LLM 用の PNG プレビューを作る。SVG が必要になったら切り出した PDF から変換する。
  - 近くにあるキャプション文（"Figure 3-2 ..." など）を候補として保存する。
  - 領域の検出に失敗したページは、ページ全体を描画したものを保存する。
- 出力は `chunks`・`figures` テーブルと S3 に書く。

### 7.3 生成タスク（ECS Managed Instances / GPU）

**構成**

- インスタンス: g6.xlarge（NVIDIA L4 24GB）、オンデマンド。Spot は中断に備えたリトライ設計が必要なので後回しにする。
  - 在庫切れに備えて、g6.2xlarge（同じ L4 1 枚で CPU とメモリが倍）、g5.xlarge・g5.2xlarge（A10G 24GB）も候補に入れる。どれも g6.xlarge より高く（g5.xlarge は約 1.25 倍）、Managed Instances は候補の中から安いものを選ぶ。
  - L4 と A10G のどちらでも動くよう、KV キャッシュは FP8 にしない（A10G で FP8 の KV キャッシュが使えるかは確かめていない。16k トークン × 8 本なら FP16 でも収まる）。
- 1 つのタスク定義に 2 つのコンテナを並べる。
  - `vllm`: OpenAI 互換サーバー
  - `worker`: Python。OpenAI 互換 API で `vllm` を呼ぶ
- モデル: **Gemma 4 26B-A4B-it（AWQ 4bit）**、thinking 無効。JSON Schema による構造化出力（guided decoding）を使う。
  - 選定理由: L4 での実働例がある、MoE で速い（推論時に使うのは 4B 分）、Apache 2.0、日本語の品質が上位
  - モデル名は設定で差し替えられるようにする。Qwen3.6-27B（AWQ）と数十件ずつ出力を比べる A/B 比較は実装後に行う。
- モデルの重み（約 16GB）はコンテナイメージに焼き込まず、S3 から読み込む。
  - 重みは [cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit](https://huggingface.co/cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit)（L4 1 枚での実働例があるもの）を `s3://<bucket>/models/gemma-4-26B-A4B-it-AWQ-4bit/` に置き、vLLM の Run:ai Model Streamer（`--load-format runai_streamer`）で S3 から直接読む。
  - vLLM は公式イメージ `vllm/vllm-openai` を Docker Hub から pull する。バージョンはダイジェストで固定する（VOICEVOX も同じ）。
- vLLM の L4 向け設定の目安: `--max-num-seqs` を 8〜16 に下げる、長いコンテキストでは chunked prefill を使う、テキストのみなのでマルチモーダル入力を無効にする、KV キャッシュは FP8 にする（L4 だけで動かす場合。今は A10G も候補なので使っていない）。
- ネットワーク: NAT ゲートウェイ（月 $45 前後）を置かず、パブリックサブネットだけにする。タスクのネットワークモードは `host` にして、インスタンスのパブリック IP で Data API に出る（`awsvpc` だとタスクにパブリック IP が付かない）。ワーカーは `localhost` で vLLM を呼ぶ。S3 にはゲートウェイエンドポイントを通る。
- ワーカーは、同じタスクの vLLM がモデルを読み込み終わる（`/v1/models` が応答する）まで待ってから生成を始める。待っているあいだのジョブの段階は `waiting_gpu`。
- インスタンスロールの名前は `ecsInstanceRole` で始める。AWS 管理の基盤ロールのポリシーは、その名前のロールにしか `iam:PassRole` を許さない。

**生成の 2 段階**

1. **知識項目の抽出**: チャンクごとに、要点・重要度・参照ページ・トピック・出典の種類（原典に明記 / 原典から推論 / LLM の補足）を抽出する。
2. **投稿の生成**: 1 つの知識項目から、切り口の違う投稿を複数作る。
   - 意外な発見型 / 問題提起型 / 実務 Tips 型 / クイズ型
   - それぞれに詳しい解説（`detail`）も生成しておく（その場での推論はしないため）
   - 1 冊あたり 300〜500 投稿を想定

**所要時間とコスト（見込み）**

- コールドスタート: 約 8 分半（2026-12-13 の実測。インスタンスの確保とイメージの pull に約 6 分半、vLLM の起動と重みの読み込みに約 2 分）。「アップロードしたら放っておいて、あとで見る」バッチ処理なので許容する。
- 生成: サンプル教材（12 ページ・15 チャンク）で約 3 分（実測）。実在の書籍 1 冊分は未計測。
- 費用: g6.xlarge のオンデマンド $1.167/時 + Managed Instances の管理費 $0.091/時 ≒ 1 冊あたり約 $1.3。

### 7.4 音声タスク（Fargate / CPU）

- 重要度が高い上位 30 項目（`DOPA_SHORTS_PER_MATERIAL`）について、ショートのエピソード JSON（[schemas/episode.schema.json](../schemas/episode.schema.json)）を生成タスクの中で作っておく（`shorts` テーブル）。
- 音声タスクは、VOICEVOX Engine（CPU 版、`voicevox/voicevox_engine:cpu-*`）とワーカーを 1 つのタスクに並べる（4 vCPU / 8GB）。ワーカーは `localhost` で VOICEVOX を呼ぶ。
- セリフごとに WAV を作り、その実際の長さからタイムライン（セリフごとの開始・終了の秒数）を確定する（秒数は LLM に決めさせない）。
- セリフの音声は Python の `wave` で 1 本の WAV につなぎ、S3（`materials/{id}/shorts/{short_id}/audio.wav`）に保存する。ffmpeg は使わず、圧縮もしない（30〜60 秒で 1.5〜3MB 程度）。動画のエンコードもしない。
- 資料を「完了」にするのは、音声タスクが終わってから。生成タスクが世代を切り替えた時点で投稿はタイムラインに出るが、資料は「生成中」のままにする。音声タスクが失敗しても、投稿はすでに表示されているので、資料は「完了」にする。

### 7.5 LLM 呼び出しの抽象化

パイプラインは LLM を OpenAI 互換 API で呼ぶ。エンドポイントとモデル名は環境変数で切り替える。

| 環境 | 実行するもの |
|---|---|
| クラウド | 生成タスク内の vLLM |
| ローカル | Ollama または LM Studio。開発機（Apple M5 Pro / 48GB）では本番と同じ Gemma 4 26B-A4B を 4bit で動かせるので、プロンプトの調整結果が本番とずれにくい |

---

## 8. フィード

### 8.1 v1 の並べ方（ルールベース）

1. 未読の投稿を優先する
2. 複数の資料の投稿を交互に混ぜる
3. いいね・ブックマークした資料やトピックの比重を上げ、「興味なし」にした方を下げる
4. 数日前にいいねした投稿を、**復習枠として約 10%** 混ぜる

### 8.2 将来の改善に向けて

- 表示時間・詳細を開いたかどうかを `post_impressions` に記録しておき、学習ベースの推薦に使う。
- 「学習価値 × 面白さ」を最適化する。滞在時間だけを最大化しない。

---

## 9. ショート動画（「できれば」の範囲）

| 項目 | 仕様 |
|---|---|
| 形式 | 縦型（9:16）、30〜60 秒 |
| 構成 | キャラクター 2 人の掛け合い。立ち絵（静止画）と字幕 |
| 元ネタ | 1 つの知識項目から 1 本。1 冊あたり重要度上位 30 本程度 |
| キャラクター | ずんだもん、四国めたん。VOICEVOX のクレジットを表示する |
| 立ち絵 | 作者の利用規約があるので、リポジトリに含めない。`mise run characters`（`scripts/make_characters.py`）が、利用規約への同意を確かめてから配布サイトの素材（PSD）をダウンロードし、表情を選んで PNG にし、S3 の `assets/characters/zundamon.png`・`metan.png` と、ローカル開発用の `data/storage/assets/characters/` に置く。ずんだもんは、めたんと向かい合うように左右反転する。置いていなければ、名前入りの丸を代わりに出す |
| 再生 | MP4 は作らない。ブラウザ上で Remotion Player がエピソード JSON と音声（WAV）を読み込んで描画する。音声と立ち絵は、サーバールートが発行する署名付き URL で読む |
| 画面 | 縦スワイプ（CSS の scroll snap）。Player は 1 つだけ置き、見ている動画に差し替えて自動で再生する（最初の 1 本はブラウザの制限でタップが要る。タップで再生を許された音声を、スワイプ後も使い続けるために 1 つにしている） |

エピソード JSON は、今後のゆっくり解説・クイズ・講義動画と共通の中間表現にする。LLM が出すのはシーンの種類（`dialogue`、`quiz`、`diagram` など）とパラメーターだけで、レイアウトや演出は Remotion のコンポーネント側で固定する。

---

## 10. インフラと運用

### 10.1 環境とデプロイ

| 対象 | 環境 | デプロイ方法 |
|---|---|---|
| Amplify Gen 3 | `production` とローカルスタック（Docker） | ローカルから `mise run deploy`（`aws amplifygen3 deploy` を呼ぶ） |
| CDK スタック | 1 つ | ローカルから `mise run deploy`（`cdk deploy` を呼ぶ） |

### 10.2 コストの安全装置

- AWS Budgets: 月額 $30 を超えたらメールで通知する。
- Step Functions: 生成ステップに 3 時間のタイムアウトを設定し、超えたらタスクを止める。
- ECS Managed Instances: `scaleInAfter` を 300 秒にして、ジョブがないときは GPU インスタンスをゼロにする。
- Amplify Gen 3 の無料プランでは、7 日間使わないとバックエンドが一時停止する。再開には `aws amplifygen3 backend resume` が必要。

---

## 11. リポジトリ構成

```text
dopa_studyio/
├── web/          # Next.js（App Router）、amplify.jsonc.example、migrations/
├── pipeline/     # Python（解析・生成・音声）。uv で管理
├── infra/        # CDK（TypeScript）、cdk.json.example
├── mise.toml     # 開発とデプロイのタスク（長いものは mise-tasks/、共通の関数は scripts/lib.sh）
├── mise-tasks/
├── schemas/      # JSON Schema（Web とパイプラインの契約）
├── samples/      # 自作のサンプル教材（記事・動作確認用）
└── docs/
```

- デプロイ先ごとに違う `web/amplify.jsonc`（アプリ名）と `infra/cdk.json`（バックエンドの URL など）はリポジトリに含めない。`mise run deploy` が、ひな形（`*.example`）から作る。
- デプロイの手順は文章ではなくタスク（`mise run deploy`）にする。何度実行してもよいように、済んでいる手順は飛ばす。

---

## 12. 品質の確認

- **自動**: 生成物が JSON Schema に合っているか。参照ページがチャンクのページ範囲に収まっているか。
- **人手**: プロンプトやモデルを変えたときに、`samples/` の教材から作った投稿を数十件ずつ目で見て比べる。
- LLM に出力を採点させる評価の仕組みは、v1 では作らない。

---

## 13. ロードマップ

| 段階 | 内容 |
|---|---|
| v1 | 本書の必達＋「できれば」 |
| 次 | 投稿者をキャラクターのペルソナにする（動画のキャラクター設計と一緒に決める）、Spot 化 |
| 動画の拡充 | ゆっくり解説・クイズ動画（10〜20 分）、講義動画、資料やトピックごとの再生リスト、全動画からのランダム自動再生 |
| 聞き流し | 画面をロックしたまま音声だけ再生するモード（HTML Audio + Media Session API）。映像は音声の再生位置に合わせて同期する |
| 学習効果 | 想起練習・間隔反復に基づく復習クイズ、理解度に応じた再出題 |
| その場での推論 | 投稿への質問・深掘り（GPU のコールドスタートを避ける手段の検討が必要） |
| 図の活用 | 保存した図の解釈、図解付きの投稿・動画 |
| その他 | MP4 エクスポート、プッシュ通知、外部情報源、パスキーでのサインイン |

---

## 14. 未確認事項とリスク

| 項目 | 内容 | 確認方法・対策 |
|---|---|---|
| ~~CLI~~ | ~~開発機の AWS CLI（2.43.5）で `aws amplifygen3` が使えるか~~ | **解決済み**（2026-12-12）。使える |
| ~~Data API の署名~~ | ~~Python から `service_role` で呼ぶときの SigV4 の署名方法~~ | **解決済み**（2026-12-12）。本番のバックエンドに対して、botocore の署名で insert / select / delete できた。注意点は下の「スパイクで分かったこと」 |
| Data API のサイズ制限 | 署名付きリクエストのボディは 1 MiB まで。64 KiB を超えると、混雑時に 503 が返ることがある | チャンク・投稿の書き込みを小分けにし、503 は待ってからリトライする |
| ~~コールドスタート~~ | ~~Managed Instances では新しいインスタンスのイメージキャッシュが空で、毎回フルで pull する~~ | **実測済み**（2026-12-13）。タスクの投入から生成の開始まで約 8 分半（インスタンスの確保と vLLM のイメージの pull に約 6 分半、vLLM の起動に約 2 分）。重みの S3 からの読み込みは 30 秒足らず |
| CUDA の互換性 | Managed Instances（Bottlerocket）の GPU ドライバと vLLM イメージの CUDA のバージョン差 | 2026-12-13 時点では、vLLM v0.35.0（CUDA 13 系）が `VLLM_ENABLE_CUDA_COMPATIBILITY=1` 付きで動いた。外して動くかは試していない |
| 容量不足 | 2026-12-13 の実測では、在庫のない AZ（ap-northeast-1a）に当たると、別の AZ を探さずに数秒でタスクが失敗した（`TaskFailedToStart`、`InsufficientInstanceCapacity`）。長く PROVISIONING のまま止まる場合もあるとされる | サブネットを 3 つの AZ に置き、起動の失敗は Step Functions で待ちながら何回か（合計約 10 分）起動し直す。止まったままのときは生成ステップのタイムアウトで打ち切る。それでも失敗したら、停止の理由をジョブのエラーとして資料管理画面に出す |
| 生成速度 | 実在の書籍 1 冊分の時間は未計測 | サンプル教材では約 3 分（ローカルの Ollama の約 3 倍速い）。実在の書籍で計測する |
| ホストのメモリ | g6.xlarge のメモリは 16GB でぎりぎり | CPU オフロードは使わない。Run:ai Model Streamer の読み込みバッファを 4GiB に制限する |
| GPU のクォータ | 新しいアカウントでは、G 系インスタンスのオンデマンドの vCPU 上限が 0 のことがある | デプロイ前に Service Quotas の「Running On-Demand G and VT instances」が 8 以上かを確かめる（候補のうち最大の g6.2xlarge・g5.2xlarge が 8 vCPU） |
| ~~インスタンスのパブリック IP~~ | ~~Managed Instances がパブリックサブネットでパブリック IP を付けるか~~ | **解決済み**（2026-12-13）。NAT なしのパブリックサブネットで、ECS への登録・Docker Hub からの pull・Data API の呼び出しができた |
| ~~host ネットワークのタスクロール~~ | ~~host ネットワークのタスクから、タスクロールの認証情報が取れるか~~ | **解決済み**（2026-12-13）。vLLM は S3 から重みを読め、ワーカーは S3 と Data API に書き込めた |
| vLLM での空白の暴走 | vLLM の構造化出力では、投稿の生成で空白の暴走が残っている（2026-12-13 の実測で 56 回中 5 回。ローカルの Ollama では 0 回） | ストリーミングで打ち切って作り直しているので、結果には影響しない。実在の書籍で頻度を見て、多ければ原因を調べる |

### 14.1 スパイクで分かったこと（Python から Data API を `service_role` で呼ぶ）

[pipeline/scripts/spike_data_api.py](../pipeline/scripts/spike_data_api.py) で確認した。

- 署名のサービス名は `amplifygen3`（`execute-api` ではない）。エンドポイントはこれを `amplifygen3:Connect` の権限として扱う。botocore の `SigV4Auth(credentials, "amplifygen3", region)` で署名すればよい。
- バックエンドの URL（`https://<app>.backend.amplify.app`）にはリージョンが含まれないので、署名のリージョンは `AWS_REGION`（ap-northeast-1）から与える。
- **クエリ文字列は、SigV4 の正規化と同じ規則でエンコードしてから署名して送る。** botocore は URL に書かれたクエリをエンコードせずにそのまま署名に使う（`select=id,title` のまま）が、サーバーは SigV4 の規則どおりエンコードして（カンマは `%2C`）署名を検証するため、署名が一致せず 401（`invalid_credential`）になる。カンマを含まないクエリでは問題が出ないので気づきにくい。
- `aws login` で取得した認証情報を botocore で読むには、`botocore[crt]` が必要。
- マイグレーションでは `service_role` にも明示的に grant しておく（`materials` はこの状態で動作を確認した。grant なしで動くかは試していない）。
- ローカルスタックは署名を検証しないので、署名まわりの確認はデプロイ済みのバックエンドでしかできない。

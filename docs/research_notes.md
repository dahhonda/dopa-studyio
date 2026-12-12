# 調査メモ

[design.md](./design.md) を書くまでに調べたこと、検討したことのうち、今後の開発でも参照しそうなものをまとめる。
設計の決定事項そのものは design.md にあり、ここにはその根拠になった事実・比較・不採用にした選択肢を残す。

- 調査時期: 2026-11〜12
- 出典: 事前に ChatGPT と相談した内容と、設計時の調査（Web 検索、AWS の公式ドキュメント）
- **注意**: 料金、モデル、サービスの仕様は変わりやすい。実装で数値に頼る前に一次情報を確認し直すこと。

---

## 1. 既存のツール・サービス

自作する前に調べた「AI でゆっくり解説風の動画を作る」ツール。

### 1.1 SaaS

| ツール | 特徴 |
|---|---|
| [YukkuriGen](https://yukkurigen.com/) | 台本生成から音声（VOICEVOX）・字幕・立ち絵・MP4 出力まで自動化。霊夢・魔理沙、ずんだもん・四国めたんに対応。MCP と REST API があり、パイプラインに組み込みやすい。MP4 の書き出しは 1 分 1 クレジット |
| [AI BunCho](https://bun-cho.work/) | 2 人の掛け合い動画。30 秒〜16 分、縦型・横型。口パク・まばたき、YMM4 プロジェクトの取り込み |
| [NoLang](https://no-lang.com/) | テーマ・台本・PDF・PowerPoint から解説動画を生成。ずんだもんなどに対応、霊夢・魔理沙（AquesTalk）はなし |
| [Vrew](https://vrew.ai/ja/) | テーマから台本・画像・音声・字幕を生成。編集機能が充実 |
| [Shorty](https://shorty.mazenture.com/) | 雑学ショートの自動生成 |
| [To-thinks](https://tothink.jp/) | ゆっくり・ずんだもん向けの台本作成。YMM4 対応 |
| [YukkuriWrite](https://www.yukkuriwrite.com/) | 会話やストーリー構成の支援。動画出力は別に必要 |
| [NotebookLM](https://notebooklm.google.com/) | PDF から 2 人の AI ホストが話す音声解説・動画解説を作れる。手軽だが、長さ（10〜20 分）、キャラクターの口調、クイズの出題タイミング、シリーズ全体での重複管理は細かく制御できない |

### 1.2 OSS

| プロジェクト | 内容 |
|---|---|
| [auto_yukkuri_movie_maker](https://github.com/HaruhiMizuguchi/auto_yukkuri_movie_maker) | LLM・TTS・画像生成を組み合わせ、テーマ選定から YouTube 投稿まで自動化 |
| [Yukkuri_Gen](https://github.com/rintaro-s/Yukkuri_Gen) | 実況音声を Whisper で文字起こしし、LLM で掛け合いの台本に変換。Ollama / LM Studio、VOICEVOX、FFmpeg を使う |

どちらも安定性・保守状況は未確認。

### 1.3 自作する理由

- 書籍本文を外部サービスに送らずに済む（§2）。
- 1 冊からシリーズを計画的に作り、重複を管理したい。
- 動画だけでなく X 風の投稿フィードや推薦と統合したい。

---

## 2. 著作権・ライセンス

**法的な助言ではない。** 日本の著作権法（2026-11 時点）と文化庁の公表資料に基づいて整理した、検討時の理解。

### 2.1 行為ごとのリスクの目安

| 行為 | 目安 | 理由 |
|---|---|---|
| 正規に購入した PDF を自分の環境で解析する | 低 | 私的使用のための複製（30 条 1 項）が適用され得る |
| 自分で LLM を動かして動画を作り、自分だけで見る | 低 | 私的使用の範囲に収まるなら比較的安全 |
| PDF 全文を外部の LLM API に送る | 要確認 | 送信先での複製・保存や利用規約を確認する必要がある |
| 汎用の変換ツールを GitHub で公開する | 低 | 書籍データを含まず、DRM の回避機能がなければ一般にリスクは低い |
| 記事に書籍の本文・図表・生成した台本を載せる | 要確認 | 引用が成立するか、元の表現と似ていないかを個別に確認する |
| 書籍の内容をほぼ再現した動画を公開する | 高 | 元の表現の複製・翻案にあたり得る |

### 2.2 押さえておく条文と考え方

- **30 条 1 項（私的使用のための複製）**: 個人的な範囲での利用なら認められ得る。ただし次の点に注意する。
  - 技術的保護手段（DRM）を回避した複製は例外になる。DRM 解除の機能は作らない。
  - 業務として作り、社員に配るような使い方には適用されない。
  - 法律上問題がなくても、電子書籍の購入元やサービスの利用規約は別に守る必要がある。
- **30 条の 4（非享受目的の利用）**: 「AI に入力するから常に合法」ではない。文化庁の FAQ（6-⑲）では、書籍を RAG に取り込んで要約する例について、元の創作的表現を出力しない仕様なら適用され得るが、出力する目的の仕様なら適用されないとしている。
- **32 条（引用）**: 引用の必要性、自分の文章との区別、主従関係、出所の明示が必要。出典を書けば自由に転載できるわけではない。
- 技術的な事実・アイデア・原理そのものは保護されないが、それを説明する文章や独創的な図表は保護され得る。言い換えても、元の表現の特徴が残っていれば問題になり得る。

一次資料:

- [e-Gov: 著作権法](https://laws.e-gov.go.jp/law/345AC0000000048)
- [文化庁: 文化芸術活動に関する法的問題の FAQ](https://www.bunka.go.jp/seisaku/bunka_gyosei/kibankyoka/faq/index.html)（6-⑲）
- [文化庁: AI と著作権について](https://www.bunka.go.jp/seisaku/chosakuken/aiandcopyright.html)

### 2.3 OSS 公開と記事執筆の注意

- 書籍の本文・図表・書籍固有の台本を、テストデータやサンプルとして同梱しない。
- 一度コミットした PDF や書籍本文は、後で消しても Git の履歴に残る。`data/`・`output/` のような置き場は最初から `.gitignore` に入れておく。
- 記事では、書名・著者・出版社を紹介するのは通常問題ない。本文の転載や、生成した要約・台本の掲載は避ける。
- 記事とリポジトリのサンプルには自作の架空教材を使う。利用者がサンプルから同じ処理を再現できるという技術的な利点もある。教材の例: 「Web API パフォーマンス設計入門」（応答時間とパーセンタイル、キャッシュと Cache Stampede、N+1 とインデックス、タイムアウト・リトライ・サーキットブレーカー）。

### 2.4 公開前チェックリスト

- [ ] PDF は正規に入手したものを使い、DRM の解除はしない
- [ ] 購入元の電子書籍ライセンスを確認した
- [ ] 書籍本文を外部の LLM API に送っていない
- [ ] 生成した動画・台本・中間データを一般公開しない
- [ ] リポジトリに実在の書籍の本文・PDF・図表を含めない
- [ ] Git の履歴・ログ・テストデータに書籍データが残っていない
- [ ] 記事のサンプルは自作の教材から作った
- [ ] VOICEVOX・立ち絵などの素材のライセンスを確認した

### 2.5 コードのライセンスの比較

| ライセンス | 商用利用 | 権利侵害する使い方の禁止 | 備考 |
|---|---|---|---|
| **Apache-2.0**（採用） | 許可 | ライセンスでは禁止できない | 普及しやすく、他の OSS と組み合わせやすい |
| GPLv3 / AGPLv3 | 許可 | 禁止できない | 派生物のソース公開を求めるライセンスで、使い方は縛らない |
| PolyForm Noncommercial 1.0.0 | 原則禁止 | 非商用の公開は制限できない | 教育機関・非営利団体などは許可対象。厳密な意味での OSS ではない（source-available） |
| 独自の個人学習限定ライセンス | 条件次第 | 条件として書ける | 生成物の利用まで拘束できるかは不確か。条文は弁護士の確認が必要 |

採用理由: 自分が権利を持つ文書やパブリックドメインの文書から作った動画の公開・商用利用まで禁止するつもりはない。禁止したいのは権利侵害だけで、それはライセンスではなく README の利用方針、機能設計、サンプルの作り方で対応する。

README に載せる利用方針の文案:

> 本プロジェクトは、文書から個人学習向けの解説動画・クイズ動画を生成するためのツールです。
> 本ツールは、利用者自身が著作権を保有する文書、パブリックドメインの文書、適切な許諾を得た文書、または著作権法上認められる範囲で利用する文書を対象としています。
> 生成コンテンツの公開・配布・商用利用は一律に禁止しません。ただし、利用者は入力文書および生成コンテンツについて、必要な権利・許諾を確認し、適用される法令を遵守する責任があります。
> 本プロジェクトは第三者の著作権侵害を目的としておらず、そのような利用を推奨するものではありません。
> 本ツールのライセンスは Apache License 2.0 です。この利用方針はライセンスに追加の制限を課すものではありません。

### 2.6 依存先・素材のライセンス

- **Remotion**: ソースは公開されているが独自ライセンスで、OSI の定義する OSS ではない。個人と 3 人以下の小規模組織は無料（商用・非商用を問わない）。それ以外の企業は Company License が必要。クラウドでの自動レンダリングも許可されている。**Remotion Player での再生は、課金対象の render に数えられない。**
  - 自作コードを Apache-2.0 で公開し、Remotion を依存パッケージとして使うのは問題ない。Remotion 公式の [typewriter テンプレート](https://github.com/remotion-dev/typewriter) も、自作部分を MIT にしている。
  - Remotion 本体のコードをコピーして Apache-2.0 で再配布はしない。
  - README に、Remotion が別ライセンスであることを明記する（[Remotion License](https://www.remotion.dev/docs/license)、[Authoring a Remotion library](https://www.remotion.dev/docs/authoring-packages)）。
- **VOICEVOX**: キャラクターごとに所定のクレジット表記が必要。立ち絵には別の利用条件がある。公開する OSS には素材を同梱せず、利用者に配置してもらう。
- **FFmpeg**: ビルド構成によってライセンスが変わる。配布する場合は確認する。

---

## 3. 動画生成の技術選定

### 3.1 動画生成 AI に直接作らせない理由

Wan 2.2、LTX-2、HunyuanVideo など、ローカルで動く動画生成モデルはある。ただし主な用途は短いクリップで、技術解説の長尺動画には向かない。

| 評価項目 | 動画生成 AI | LLM ＋ レンダラー |
|---|---|---|
| 10〜20 分の動画 | 非常に難しい | ◎ |
| 日本語字幕の正確さ | 不安定 | ◎ |
| コード・数式・図解 | 不正確になりやすい | ◎ |
| キャラクターの一貫性 | 難しい | ◎ |
| クイズのタイミング制御 | 難しい | ◎ |
| 再現性 | 低い | 高い |
| GPU の負荷 | 大きい | 小さい |
| 映像の華やかさ | ◎ | テンプレート次第 |

将来、オープニングやイメージ映像のような素材だけを動画生成 AI に作らせる余地はある。

### 3.2 LLM に ffmpeg のコマンドを書かせない理由

- 生成されるコマンドが安定しない。フィルター構文やエスケープで失敗しやすい。
- 再現性が低く、推論コストが無駄にかかる。
- 任意のコマンドを実行させるセキュリティリスクがある。

代わりに、LLM には動画の設計図（シーンの種類とパラメーターを並べた JSON）を出させ、実装済みのレンダラーがそれを解釈する。たとえば `type: "quiz"` なら「問題と選択肢を表示 → 読み上げ → 10 秒のカウントダウン → 正解をハイライト → キャラクターが解説」という流れはレンダラー側で固定する。

### 3.3 レンダラーの候補

| ツール | 向いていること |
|---|---|
| **Remotion**（採用） | React で画面とアニメーションを定義する。立ち絵・字幕・クイズ・図解をコンポーネントとして再利用できる |
| FFmpeg | 音声・映像の合成とエンコード。複雑なレイアウトをフィルターだけで管理するのはつらい |
| Manim | 数式・グラフ・アルゴリズムの可視化。挿入映像向け |
| MoviePy | Python で合成・編集。凝った UI やアニメーションは自作が増える |

### 3.4 音声と映像の同期

LLM に秒数を決めさせない。VOICEVOX でセリフごとに WAV を作り、その実際の長さと決めておいた余白・クイズの待ち時間からタイムラインを確定する。

### 3.5 Remotion Player と MP4 の比較

| 機能 | Remotion Player | MP4 ＋ `<video>` |
|---|---|---|
| 生成時のエンコード | 不要 | 必要 |
| インタラクティブなクイズ | ◎ | △ |
| 動画内の情報を後から直す | ◎ | 再エンコードが必要 |
| スマホでの安定した再生 | ブラウザ次第 | 比較的安定 |
| 画面ロック中の音声再生 | 要検証 | 比較的実現しやすい |
| オフライン再生 | 別に実装が必要 | ファイルを保存すればよい |

- `@remotion/player` はブラウザ上でリアルタイムに描画する。`@remotion/renderer` は MP4 などに書き出す。同じコンポーネントを両方に使えるので、MP4 エクスポートは後から足せる。
- `@remotion/web-renderer` を使うと、対応ブラウザでは FFmpeg なし（WebCodecs）で書き出せる。使える HTML/CSS に制約がある。
- ブラウザは、非表示のページで `requestAnimationFrame()` を抑制する。画面ロック中の聞き流しには、音声を HTML `<audio>` で独立して再生し、[Media Session API](https://developer.mozilla.org/docs/Web/API/Media_Session_API) でロック画面の操作と連携させるのがよい。映像は、画面に戻ったときに音声の再生位置へ再同期する。

---

## 4. X もどき（投稿フィード）の検討

### 4.1 X を眺め続けてしまう理由と、それを学習に使う考え方

| 技術書を読む | X を眺める |
|---|---|
| 読むものを自分で決める | 次々に勝手に出てくる |
| 始めるのに気力がいる | ほぼ気力ゼロで始められる |
| 理解に時間がかかる | 数秒〜数十秒で一区切り |
| 面白くなるまで時間がかかる | 面白くなければすぐスクロール |

自分の使い方は「特に目的もなく『おすすめ』を延々とスクロールする」タイプ。なので、RSS リーダーのような「勉強になる情報の一覧」ではなく、**知識を教える投稿ではなく、知識を面白がらせる投稿**を、おすすめ欄のように流すことを目指す。

### 4.2 投稿の切り口

同じ知識項目から、次のような別々の切り口で書き分ける。

- 意外な発見型: 「従来の常識に反して…」
- 問題提起型: 「この問題、どう解決する？」
- 実務 Tips 型: 「実際の AWS 構成ではこう使える」
- 比較型: 「従来の手法と何が違う？」
- 雑学型: 「実はこの技術の起源は…」
- クイズ型

### 4.3 推薦で考慮したい観点

学習価値、面白さ、新規性（既に知っている内容でないか）、難易度、意外性、多様性。
「学習価値 × 面白さ」を最適化し、滞在時間だけを最大化しない。

将来のフィード配分の仮説（v1 の外部情報源なしでは使わない）:

| 割合 | 内容 |
|---|---|
| 40% | 既に興味のある分野 |
| 30% | 隣接する分野 |
| 20% | 未知の分野 |
| 10% | 過去に見た内容の復習 |

学習用途では探索（exploration）そのものに価値がある。Contextual Bandit などを試す題材にもなる。

### 4.4 興味を推定する行動シグナル

スクロールを止めた時間、投稿を展開したか、原典を開いたか、ブックマーク、「興味なし」。
長く読んだからといって学習できたとは限らないので、翌日に覚えているか、実際に深掘りしたかも評価に入れたい。

### 4.5 検証したいこと

一番確かめたいのは「勉強になるか」ではなく、**X を無意識に開く瞬間に、代わりにこれを開きたくなるか**。
評価指標の候補: X の利用時間が減ったか、翌日に覚えていることが増えたか、実際に試した技術が増えたか。

### 4.6 外部の情報源（将来の拡張用）

| 情報源 | 取得方法 |
|---|---|
| AWS What's New | RSS |
| arXiv | 公式の RSS / API（分野別） |
| Zenn・Qiita | RSS など |
| GitHub のリリース | Atom / API |
| Bluesky | AT Protocol API。自作フィードの仕組みもある |
| X | 公式 API（2026-11 時点で従量課金）。利用規約で、書面の同意がないスクレイピングは禁止 |

RSS 収集の土台には OSS の Miniflux（HTTP API と Python / Go の公式クライアントあり）が使える。

---

## 5. 学習コンテンツの作り方

- **章ではなく、実務で出会う問題を単位にする。** 例: 「キャッシュを入れたのに DB の負荷が増えたのはなぜ？」「TTL を短くすれば整合性の問題は解決する？」。1 本の中心になる問いは 1〜2 個にする。寝落ちしても、翌日に同じエピソードを見直すだけで済む。
- **知識を抽出するときの評価軸**: 実務との関連度、重要度（知らないと重大な問題につながるか）、汎用性、意外性、学習の難易度。業務内容（例: AWS でのバックエンド開発）を LLM に与えて優先度を付けさせる。ただし、重要度の高いものだけを残すと、知らないと理解が不完全になる基礎知識まで捨ててしまうので、それも残す。
- **クイズ＋解説のハイブリッド形式**: 聞いているだけでも「自分ならどうするか」を考える機会が生まれる。四択だけでなく、設計レビューや障害原因の推理の形式もある。
- **出典の 3 区別**: 原典に明記された知識 / 原典から合理的に導ける説明 / LLM が外部知識として補足した情報。混ぜないことでハルシネーションを検証しやすくする。
- **学習科学**: 思い出す練習（retrieval practice）と間隔を空けた復習（spaced practice）は長期記憶に効く。ただし毎回クイズを強制すると X の代わりとしては面倒なので、受動的なスクロールを基本にして、ときどき自然に復習させる。

---

## 6. AWS Amplify Gen 3

2026 年に再ローンチされた新しい Amplify。CLI は `aws amplifygen3`（AWS CLI に同梱）。

- **東京リージョンで使える**（GA は 9 リージョン、アジア太平洋はムンバイ・シドニー・東京。[InfoQ 2026-12-07](https://infoq.com/news/2026/12/aws-amplify-relaunch-postgres)、[Classmethod の検証記事](https://dev.classmethod.jp/en/articles/aws-amplify-gen3-getting-started/)）。
- **バックエンド**: マネージド PostgreSQL 17（デプロイ先は Aurora PostgreSQL）、サインイン、RLS、Data API（PostgREST 互換の `/rest`）。ローカルスタックは Docker（または Finch）で動く。
- **スキーマ変更**: `migrations/` に新しいファイルを足していく（`local migration create`）。適用済みのファイルは編集しない。テーブルは `public` スキーマに置き、マイグレーションの中で grant・RLS の有効化・ポリシーまで書く。ポリシーでは `(select auth.uid())` を使う。
- **サインイン**: Cognito ではなく、バックエンドに組み込まれたもの。`amplify.jsonc` の `backend.auth` で設定する。
  - メール＋パスワード、パスキー、ソーシャル（Google・GitHub など）、汎用 OIDC
  - `emailAndPassword.disableSignUp: true` で新規登録を閉じられる（招待制）
  - `backend.auth` を書くと既定値が丸ごと置き換わるので、`"emailAndPassword": {"enabled": true}` を必ず含める
  - `appName` を設定しないと、利用者には「App」と表示される
- **統合（integration）**: `s3`・`dsql`・`bedrock`・`custom` の 4 種類。どれも**既存のリソースをつなぐだけ**で、Amplify はリソースを作らない。統合の環境変数はサーバー側だけで使え、ブラウザには出ない。`custom` 統合は、環境の権限を `full` モードにしないと接続できない。
- **できないこと**:
  - ファイルストレージ（S3 バケットは自分で作り、`s3` 統合でつなぐ）
  - cron・スケジュール実行・バックグラウンドの関数・WebSocket
  - 長時間の処理（サーバー処理は 60 秒でタイムアウトし、その後も処理は止まらずに走り続ける。Next.js の middleware は約 10 秒）
  - 6 MB を超えるリクエストボディ（空の 400 が返る）
- **Data API を `service_role` で呼ぶ**: RLS を迂回する。キーではなく SigV4 で署名したリクエストで、署名する ID には `amplifygen3:Connect` の権限が要る。公式 SDK（JS）の `createClient(url, { awsCredentialsProvider })` か `createServerAdmin` を使う。署名付きリクエストのボディは 1 MiB まで。64 KiB を超えると混雑時に 503 が返ることがあるので、待ってからリトライする。ローカルスタックでは署名を検証しない。
- **無料プラン**: どのブランチも 7 日間使われないと、バックエンド全体が一時停止する。`backend resume` で再開する。月の BCU 時間を使い切った場合や、ストレージ上限に達した場合も一時停止する。
- **DB の接続数**: 既定の最大 1 BCU では 150 接続まで。

---

## 7. ECS Managed Instances（GPU バッチ）

- **GPU**: G4dn / G5 / G6 / G6e / G6f / G7e / P4d / P5 などに対応。NVIDIA ドライバと CUDA は入っている。Fargate は GPU 非対応なので、GPU を使うなら Managed Instances か EC2。
  - [インスタンスタイプ](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instances-instance-types.html)
  - [GPU](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instances-gpu.html)
- **OS**: Bottlerocket 固定。カスタム AMI も SSH も使えない。インスタンスは最長 14 日で入れ替わる（[概要](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ManagedInstances.html)）。
- **CUDA の互換性**: ドライバの更新で CUDA のバージョンがずれることがある。AWS のサンプルは `VLLM_ENABLE_CUDA_COMPATIBILITY=1` で回避している。
- **Spot**: 2025-12 から対応。キャパシティプロバイダーの起動テンプレートで `capacityOptionType` に `SPOT` を指定する（`ON_DEMAND` / `SPOT` / `RESERVED`、既定は `ON_DEMAND`）。中断は 2 分前に通知される。
- **ゼロまで縮退できる**: タスクのないインスタンスは `scaleInAfter`（0〜3600 秒。`-1` で無効）が過ぎると自動で終了する（[infrastructure optimization](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instances-infrastructure-optimization.html)）。スタンドアロンのタスク（RunTask）は統合の対象外なので、処理中に止められる心配はない。
- **コールドスタート**: AWS 公式サンプル（vLLM、重みを焼き込んだ約 14GB のイメージ）で、ジョブ投入から最初の出力まで約 13 分（SQS アラームの待ち最大 2 分を含む。[AWS ブログ](https://aws.amazon.com/blogs/containers/run-gpu-batch-inference-on-amazon-ecs-managed-instances-with-scale-to-zero/)）。
  - 新しいインスタンスはイメージキャッシュが空で、毎回フルで pull する。キャッシュはタスクの停止から 15 分で消える（[pull の挙動](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instance-pull-behavior.html)）。
  - SOCI（遅延 pull）は Managed Instances のドキュメントに記載がない（Fargate だけ）。
  - 短縮策: 重みを S3 から直接読み込む（vLLM の Run:ai streamer）、ECR の VPC エンドポイント、データボリュームを大きめにする（既定 80GiB）。
- **料金**: EC2 の料金に管理費が上乗せされる。どちらも秒課金（最低 1 分）。管理費は購入オプションによらず同額で、Spot にもかかる。G 系の管理費は 2026-07 に 35% 値下げされた（[料金](https://aws.amazon.com/ecs/managed-instances/pricing)）。

  東京の時間単価（USD、2026-12 の Price List API）:

  | タイプ（GPU / VRAM） | オンデマンド | Spot（変動） | 管理費 |
  |---|---|---|---|
  | g6.xlarge（L4 / 24GB） | 1.167 | 約 0.58 | 0.091 |
  | g5.xlarge（A10G / 24GB） | 1.459 | 約 0.71 | 0.114 |
  | g6e.xlarge（L40S / 48GB） | 2.699 | 約 1.39 | 0.211 |

- **Step Functions から起動する**: `arn:aws:states:::ecs:runTask.sync`。`LaunchType` は指定できないので、`CapacityProviderStrategy` で Managed Instances のキャパシティプロバイダーを指定する。タスク定義の `requiresCompatibilities` に `MANAGED_INSTANCES` を入れ、ネットワークモードは `awsvpc` にする。
- **容量不足のとき**: タスクがすぐには失敗せず、長く PROVISIONING のまま止まる。ステートに `TimeoutSeconds` を付け、サブネットを複数 AZ にする（[トラブルシューティング](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instances-errors.html)）。
- **キャパシティプロバイダー戦略**: 1 つの戦略には 1 種類しか入れられない（Managed Instances・Auto Scaling グループ・Fargate を混ぜられない）。

### 7.1 他の方式との比較

| 方式 | 特徴 |
|---|---|
| **ECS Managed Instances**（採用） | ドライバ・AMI・パッチ・後片付けを AWS に任せられ、運用が一番楽。コールドスタートは 10〜15 分 |
| EC2 の start / stop | 停止中は EBS 代だけ（100GB で月 10 ドル前後）。イメージと重みが EBS に残るので、起動は 2〜5 分で最速。ドライバや OS の保守と、止め忘れ対策は自分でやる |
| AWS Batch（GPU） | minvCpus=0 でゼロまで縮退でき、管理費はかからない。`submitJob.sync` で起動する。カスタム AMI に重みを焼けば速くなる。設定が増える |
| SageMaker 非同期推論 | MinCapacity=0 に対応。ml.* インスタンスが割高で、作法も多い。この用途では一番重い |

---

## 8. オープンウェイト LLM（L4 24GB 向け）

### 8.1 候補

| モデル | ライセンス | L4 での形 | 評価 |
|---|---|---|---|
| **Gemma 4 26B-A4B-it**（採用） | Apache 2.0 | MoE（推論時に使うのは 4B 分）。AWQ 4bit で重み約 15.5GiB、KV キャッシュは FP8。L4 で 256k コンテキストの実働例あり。単発で約 45〜51 tok/s | 日本語の品質と速さのバランスがよい。thinking なしでも JSON を素直に出す |
| Qwen3.6-27B | Apache 2.0 | dense（Gated DeltaNet とのハイブリッド）。AWQ int4 で約 16〜18GB、コンテキストは 64k 程度が現実的 | 日本語の品質は最上位クラス（Nejumi4 の 27B 級で 0.80 超）。L4 では Gemma の 2〜3 倍遅い |
| LLM-jp-4-32B-A3B（NII） | Apache 2.0 | MoE。4bit で約 17〜18GB（推定） | 日本語でスクラッチから学習、MT-Bench JA 7.82。thinking モデルで、創作では推論予算を使い切ることがある |
| Qwen3-Swallow 30B-A3B | 未確認 | 4bit で約 17〜18GB（推定） | — |
| gpt-oss-20b | Apache 2.0 | MXFP4 で約 16GB | vLLM のレシピでは L4（Ada）は対応作業中。日本語の文章は弱め |

24GB に載らないもの:

- Qwen3.6-35B-A3B: 4bit でも約 23GB でぎりぎりすぎる
- Qwen4-35B-A3B（2026-12-04 公開）: FP8 で 39.7GB、さらにホストのメモリに 20.5GB の N-gram テーブルが必要

### 8.2 L4 と量子化

- L4（SM89）は FP8 演算に対応しているが、26〜27B モデルの重みを FP8 にすると約 26GB で載らない。**重みは AWQ / INT4（Marlin カーネル）、FP8 は KV キャッシュ**に使う。
- NVFP4 は L4 では使えない。
- L4 のメモリ帯域は 300GB/s で、RTX 4090 の約 1/3。dense モデルは遅くなりやすい。

### 8.3 vLLM の設定（L4）

- `--max-num-seqs` は既定の 256 だと CUDA graph のキャプチャが収まらないので、8〜16 に下げる。
- 長いコンテキストでは `--enable-chunked-prefill --max-num-batched-tokens 4096`。
- テキストだけなら `--limit-mm-per-prompt` を 0 にすると約 1GB 空く。
- `TORCH_CUDA_ARCH_LIST=8.9`。
- 構造化出力（guided decoding、xgrammar）はモデルによらず使える。thinking モデルでは reasoning parser を設定するか、thinking を無効にする。
- vLLM のイメージは約 27GB、モデルは約 16GB。初回の起動に 8〜10 分かかった例がある。g6.xlarge のホストメモリ（16GB）はぎりぎりなので、CPU オフロードは使わない。
- Qwen3.6 の FP8 版では、Mamba state cache が OOM になるバグ報告がある。

参考: [vLLM レシピ: Gemma 4 26B-A4B](https://recipes.vllm.ai/Google/gemma-4-26B-A4B-it.md)、[GKE の L4 1 枚で Gemma 4 26B を動かした例](https://dev.to/ratibor78/running-gemma-4-26b-on-gke-with-a-single-l4-gpu-4l6g)、[QuantTrio/Qwen3.6-27B-AWQ](https://huggingface.co/QuantTrio/Qwen3.6-27B-AWQ)、[日本語 LLM の比較](https://lilting.ch/en/articles/japanese-llm-options-compared)、[Classmethod: ローカル LLM ガイド 2026 夏](https://dev.classmethod.jp/en/articles/local-llm-guide-2026-summer/)

### 8.4 生成量と時間の見積もり（推定）

- 日本語は 1 文字あたり約 0.7〜1 トークン（Gemma 4、Qwen3.5 以降はどちらも語彙が約 25 万）。140〜400 字の投稿は 1 件 150〜400 トークン。
- 投稿 500 件（入力 30 万トークン、出力 15 万トークン）: 同時 8〜16 本のバッチで合計 250〜400 tok/s とすると、decode は 8〜10 分、全体で 15〜30 分。
- system プロンプト、JSON スキーマ、知識抽出の段階まで含めると実際のトークン量は 2〜3 倍になるので、**1 冊あたり 1 時間弱**を見込む。thinking を有効にすると出力が 3〜5 倍になる。

---

## 9. 事前検討で出た AWS 構成案（参考）

設計前の検討では、次の構成が提案されていた。design.md では Amplify Gen 3 と CDK の 2 本立てに置き換えたが、部品の考え方は流用できる。

| 処理 | 技術 |
|---|---|
| フロントエンド | React ＋ Remotion Player、CloudFront で配信 |
| 認証 | Cognito |
| API | API Gateway ＋ Lambda |
| ジョブ制御 | Step Functions |
| LLM | Ollama / llama.cpp on GPU EC2 |
| 音声 | VOICEVOX Engine、連結・変換に FFmpeg |
| 保存 | S3（非公開） |
| 視聴履歴・理解度 | DynamoDB |

- 生成が終わったら GPU を止める。視聴に GPU は要らない。
- 多数の非公開ファイルを配信するなら、CloudFront の署名付き Cookie が便利（AWS も、複数の制限付きファイルにはこちらを推奨している）。
- PDF 本体や抽出した原文はクライアントに配信しない。

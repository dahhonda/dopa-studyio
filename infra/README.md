# infra

処理基盤の CDK スタック（`DopaStudyio`、東京リージョン）。構成の考え方は [docs/design.md](../docs/design.md) の「全体アーキテクチャ」と「生成パイプライン」を参照。

| 作るもの | 内容 |
|---|---|
| S3 バケット | PDF・図・モデルの重み。非公開。ブラウザからは署名付き URL で PUT する |
| VPC | パブリックサブネットだけ（3 AZ）。NAT なし。S3 はゲートウェイエンドポイント経由 |
| 解析タスク | Fargate（1 vCPU / 4GB）。`dopa parse` |
| 生成タスク | ECS Managed Instances（g6.xlarge。在庫がなければ g6.2xlarge・g5.xlarge・g5.2xlarge）。vLLM と `dopa generate` のワーカー。ジョブがなくなると 5 分でインスタンスを止める |
| 音声タスク | Fargate（4 vCPU / 8GB）。VOICEVOX Engine と `dopa tts` のワーカー。ショートの台本を読み上げる |
| Step Functions | `materials/{id}/source.pdf` が置かれたら、解析 → 生成 → 音声を順に走らせる。GPU の在庫切れで生成タスクが起動できないときは、約 10 分のあいだ起動し直す |
| Lambda | タスク自身が書けない資料の状態を書く（生成タスクを起動する前の「生成中」と、タスクが起動できなかった・途中で落ちたときの失敗とその理由）。呼ばれたときに資料の行がなければ（処理中に削除された）、状態は書かずに S3 の `materials/{id}/` の下を消す。そのため、成功した実行でも最後に呼ぶ |
| AWS Budgets | 月 $30 を超えたらメールで通知する（`budgetEmail` を渡したときだけ） |

## デプロイ

リポジトリのルートで `mise run deploy` を実行する（[README](../README.md)）。このスタックについては、次のことを自動で行う。

- `cdk.json.example` をもとに `cdk.json` を作る。Amplify のバックエンドの URL など、デプロイ先ごとに違う値を埋める（予算の通知先は初回に聞く）。`cdk.json` はデプロイ先ごとに違うので、リポジトリに含めない
- GPU のクォータ（Running On-Demand G and VT instances）を確かめ、8 vCPU 未満なら上限緩和の申請を出すか聞く（g6.xlarge は 4、在庫切れのときの 2xlarge は 8 vCPU）
- 初回だけ `cdk bootstrap` し、`cdk deploy` する。パイプラインのイメージは手元の Docker でビルドする
- モデルの重み（約 16GB）を Hugging Face から取ってきて、出力の `ModelUri` に置く（置いてあれば飛ばす）
- Web（Amplify）に、出力の `BucketName` のバケットを `s3` 統合でつなぐ

型チェックと合成の確認は、ルートの `mise run check` に含まれる。

## 動作の確認

- 資料管理画面から PDF を追加すると、Step Functions の実行が始まる。
- ログは CloudWatch Logs の `LogGroupName`（出力に出る）にある。ストリームの接頭辞は `parse/`・`vllm/`・`generate/`・`voicevox/`・`tts/`。
- 生成タスクでは、GPU インスタンスの起動・イメージの pull・重みの読み込みに 10〜15 分かかる見込み。

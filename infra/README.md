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
| Lambda | タスクが起動できなかった・途中で落ちたときに、資料とジョブを失敗にし、理由を記録する |
| AWS Budgets | 月 $30 を超えたらメールで通知する（`budgetEmail` を渡したときだけ） |

## 確認

```sh
npm ci
npm run build              # 型チェック
npx cdk synth --quiet      # テンプレートの生成
```

## 初回のデプロイ

`aws` と `cdk` のコマンドは、AWS の認証情報があるターミナルで実行する。

1. GPU のクォータを確かめる。「Running On-Demand G and VT instances」の値が 4 以上必要（xlarge は 4 vCPU）。
   在庫切れのときに 2xlarge（8 vCPU）も使えるようにするには 8 以上にする。

   ```sh
   aws service-quotas get-service-quota --service-code ec2 --quota-code L-DB2E81BA --region ap-northeast-1 --query Quota.Value
   ```

2. CDK を使えるようにする（アカウントとリージョンごとに 1 回だけ）。

   ```sh
   npx cdk bootstrap
   ```

3. デプロイする。パイプラインのイメージを手元の Docker で作るので、Docker を起動しておく。

   ```sh
   npx cdk deploy -c budgetEmail=<通知先のメールアドレス>
   ```

   出力の `BucketName` と `ModelUri` を控える。

4. モデルの重み（約 16GB）を S3 に置く。

   ```sh
   uvx hf download cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit --local-dir ../data/models/gemma-4-26B-A4B-it-AWQ-4bit
   aws s3 sync ../data/models/gemma-4-26B-A4B-it-AWQ-4bit <ModelUri> --exclude '.cache/*'
   ```

5. Web（Amplify）にバケットをつなぎ、デプロイする。つないだ設定は次のデプロイから効く。

   ```sh
   cd ../web
   aws amplifygen3 integration connect s3 --name storage --id <BucketName> --env production
   aws amplifygen3 deploy -e production
   ```

## 動作の確認

- 資料管理画面から PDF を追加すると、Step Functions の実行が始まる。
- ログは CloudWatch Logs の `LogGroupName`（出力に出る）にある。ストリームの接頭辞は `parse/`・`vllm/`・`generate/`・`voicevox/`・`tts/`。
- 生成タスクでは、GPU インスタンスの起動・イメージの pull・重みの読み込みに 10〜15 分かかる見込み。

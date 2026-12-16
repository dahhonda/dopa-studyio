import { App } from "aws-cdk-lib";
import { DopaStack } from "../lib/dopa-stack.ts";

const app = new App();

// cdk.json はデプロイ先ごとに違うのでリポジトリに含めない。リポジトリのルートで mise run deploy を実行すると、
// cdk.json.example をもとに、Amplify のバックエンドの URL などを埋めて作る
const backendUrl: unknown = app.node.tryGetContext("backendUrl");
if (typeof backendUrl !== "string" || !backendUrl.startsWith("https://")) {
  throw new Error("backendUrl が設定されていません。リポジトリのルートで mise run deploy を実行してください");
}
const backendBranchArn: unknown = app.node.tryGetContext("backendBranchArn");
if (typeof backendBranchArn !== "string" || !backendBranchArn.startsWith("arn:aws:amplifygen3:")) {
  throw new Error("backendBranchArn が設定されていません。リポジトリのルートで mise run deploy を実行してください");
}

new DopaStack(app, "DopaStudyio", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "ap-northeast-1" },
  backendUrl,
  backendBranchArn,
  modelName: app.node.getContext("modelName"),
  // 予算の通知先（任意）。mise run deploy が初回に聞いて、cdk.json に書く（cdk.json はリポジトリに含めない）
  budgetEmail: app.node.tryGetContext("budgetEmail"),
});

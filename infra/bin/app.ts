import { App } from "aws-cdk-lib";
import { DopaStack } from "../lib/dopa-stack.ts";

const app = new App();

new DopaStack(app, "DopaStudyio", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "ap-northeast-1" },
  backendUrl: app.node.getContext("backendUrl"),
  modelName: app.node.getContext("modelName"),
  // 予算の通知先。個人のメールアドレスをリポジトリに書かないよう、デプロイ時に -c budgetEmail=... で渡す
  budgetEmail: app.node.tryGetContext("budgetEmail"),
});

import * as path from "node:path";
import { fileURLToPath } from "node:url";
import { CfnOutput, Duration, RemovalPolicy, Size, Stack, type StackProps } from "aws-cdk-lib";
import * as budgets from "aws-cdk-lib/aws-budgets";
import * as ec2 from "aws-cdk-lib/aws-ec2";
import * as ecrAssets from "aws-cdk-lib/aws-ecr-assets";
import * as ecs from "aws-cdk-lib/aws-ecs";
import * as events from "aws-cdk-lib/aws-events";
import * as targets from "aws-cdk-lib/aws-events-targets";
import * as iam from "aws-cdk-lib/aws-iam";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as logs from "aws-cdk-lib/aws-logs";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as sfn from "aws-cdk-lib/aws-stepfunctions";
import * as tasks from "aws-cdk-lib/aws-stepfunctions-tasks";
import type { Construct } from "constructs";

const here = path.dirname(fileURLToPath(import.meta.url));

// 第三者のイメージは、タグを付け替えられても中身が変わらないよう、ダイジェストで固定する。
// 上げるときは、新しいタグのダイジェストに置き換える

/** vLLM のイメージ（v0.35.0）。Docker Hub から直接 pull する（圧縮で約 10GB） */
const VLLM_IMAGE = "vllm/vllm-openai@sha256:626d4b152473e627bf5e90e91e4e37a654e9e3701c27926e89acec55a6cc3c56";
/** VOICEVOX Engine（CPU 版、cpu-0.26.2）のイメージ */
const VOICEVOX_IMAGE = "voicevox/voicevox_engine@sha256:5bab72a79a45f2ad899a531200042800e149670d3b2ad7a5a1d66e5671ddfd3b";
/** パイプラインから見たモデル名（vLLM の --served-model-name） */
const SERVED_MODEL_NAME = "gemma-4-26b-a4b";

export interface DopaStackProps extends StackProps {
  /** Amplify Gen 3 のバックエンドの URL。パイプラインは Data API を service_role（SigV4）で呼ぶ */
  readonly backendUrl: string;
  /** そのバックエンドのブランチの ARN。Data API を service_role で呼ぶ権限（amplifygen3:Connect）を、ここに絞る */
  readonly backendBranchArn: string;
  /** S3 の models/{modelName}/ に置いた重みのディレクトリ名 */
  readonly modelName: string;
  /** 予算の通知先。未指定なら予算を作らない */
  readonly budgetEmail?: string;
}

/**
 * 処理基盤: 資料の置き場所（S3）と、アップロードを受けて解析・生成・音声合成を走らせるパイプライン。
 * Web・DB・認証は Amplify Gen 3 が持つ（docs/design.md の「全体アーキテクチャ」）。
 */
export class DopaStack extends Stack {
  constructor(scope: Construct, id: string, props: DopaStackProps) {
    super(scope, id, props);

    // ---- 置き場所 ----

    const bucket = new s3.Bucket(this, "Bucket", {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      eventBridgeEnabled: true,
      // ブラウザは署名付き URL で PDF を直接 PUT する。URL そのものが認可なので、オリジンは絞らない
      cors: [
        {
          allowedMethods: [s3.HttpMethods.PUT, s3.HttpMethods.GET],
          allowedOrigins: ["*"],
          allowedHeaders: ["content-type"],
          maxAge: 3600,
        },
      ],
      removalPolicy: RemovalPolicy.RETAIN,
    });

    // ---- ネットワーク ----
    // NAT ゲートウェイ（月 $45 前後）を置かず、パブリックサブネットだけにする。
    // GPU の容量不足に備えて、サブネットは 3 つの AZ に置く
    const vpc = new ec2.Vpc(this, "Vpc", {
      availabilityZones: ["ap-northeast-1a", "ap-northeast-1c", "ap-northeast-1d"],
      natGateways: 0,
      subnetConfiguration: [{ name: "public", subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
      gatewayEndpoints: { S3: { service: ec2.GatewayVpcEndpointAwsService.S3 } },
    });

    const cluster = new ecs.Cluster(this, "Cluster", { vpc, containerInsightsV2: ecs.ContainerInsights.DISABLED });

    const logGroup = new logs.LogGroup(this, "Logs", {
      retention: logs.RetentionDays.TWO_WEEKS,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // 解析と生成のワーカーは同じイメージ。GPU インスタンスが x86 なので amd64 で作る
    const pipelineImage = ecs.ContainerImage.fromAsset(path.join(here, "../../pipeline"), {
      platform: ecrAssets.Platform.LINUX_AMD64,
    });

    const pipelineEnv = {
      AMPLIFY_BACKEND_URL: props.backendUrl,
      AWS_REGION: this.region,
      DOPA_STORAGE: `s3://${bucket.bucketName}`,
      PYTHONUNBUFFERED: "1",
    };

    // service_role で Data API を呼ぶ権限。同じアカウントのほかのバックエンドには届かないよう、このブランチに絞る
    const dataApiPolicy = new iam.PolicyStatement({
      actions: ["amplifygen3:Connect"],
      resources: [props.backendBranchArn],
    });

    // ---- 解析タスク（Fargate） ----

    const parseTask = new ecs.FargateTaskDefinition(this, "ParseTask", {
      cpu: 1024,
      memoryLimitMiB: 4096,
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.X86_64,
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
    });
    parseTask.addContainer("pipeline", {
      image: pipelineImage,
      environment: pipelineEnv,
      logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: "parse" }),
    });
    bucket.grantReadWrite(parseTask.taskRole, "materials/*");
    parseTask.addToTaskRolePolicy(dataApiPolicy);

    // ---- 生成タスク（ECS Managed Instances / GPU） ----

    const gpuSecurityGroup = new ec2.SecurityGroup(this, "GpuSecurityGroup", {
      vpc,
      description: "GPU instances for the generate task (no inbound)",
      allowAllOutbound: true,
    });

    // AWS 管理の基盤ロールのポリシーは、名前が ecsInstanceRole で始まるロールにしか PassRole を許さない。
    // CDK が既定で作るインスタンスプロファイルは、プロファイル名にしか接頭辞が付かないので、自分で作る
    const gpuInstanceRole = new iam.Role(this, "GpuInstanceRole", {
      roleName: `ecsInstanceRole-${this.stackName}-gpu`,
      assumedBy: new iam.ServicePrincipal("ec2.amazonaws.com"),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName("AmazonECSInstanceRolePolicyForManagedInstances")],
    });
    const gpuInstanceProfile = new iam.InstanceProfile(this, "GpuInstanceProfile", {
      instanceProfileName: gpuInstanceRole.roleName,
      role: gpuInstanceRole,
    });

    const gpuCapacity = new ecs.ManagedInstancesCapacityProvider(this, "GpuCapacity", {
      ec2InstanceProfile: gpuInstanceProfile,
      subnets: vpc.publicSubnets,
      securityGroups: [gpuSecurityGroup],
      // vLLM のイメージ（展開後 25GB 前後）とログが入る大きさ
      taskVolumeStorage: Size.gibibytes(100),
      instanceRequirements: {
        vCpuCountMin: 4,
        memoryMin: Size.gibibytes(16),
        // 第一候補は g6.xlarge（L4）。在庫がないときに備えて、同じ GPU 1 枚で CPU とメモリが倍のサイズ（2xlarge）と、
        // 1 世代前の g5（A10G 24GB）も候補に入れる。どれも g6.xlarge より高い。Managed Instances は候補の中から安いものを選ぶ
        allowedInstanceTypes: ["g6.xlarge", "g6.2xlarge", "g5.xlarge", "g5.2xlarge"],
        acceleratorTypes: [ec2.AcceleratorType.GPU],
        acceleratorManufacturers: [ec2.AcceleratorManufacturer.NVIDIA],
      },
      propagateTags: ecs.PropagateManagedInstancesTags.CAPACITY_PROVIDER,
    });
    // ジョブがなくなったら 5 分で GPU インスタンスを止める（L2 にまだ項目がない）
    const cfnCapacity = gpuCapacity.node.children.find((c) => c instanceof ecs.CfnCapacityProvider)!;
    cfnCapacity.addPropertyOverride("ManagedInstancesProvider.InfrastructureOptimization.ScaleInAfter", 300);
    cluster.addManagedInstancesCapacityProvider(gpuCapacity);

    // vLLM とワーカーを 1 つのタスクに並べる。host ネットワークにして、ワーカーは localhost で vLLM を呼ぶ。
    // awsvpc だとタスクにパブリック IP が付かず、NAT なしでは Data API に届かないため
    const generateTask = new ecs.TaskDefinition(this, "GenerateTask", {
      compatibility: ecs.Compatibility.MANAGED_INSTANCES,
      networkMode: ecs.NetworkMode.HOST,
      cpu: "4096",
      memoryMiB: "14336",
    });
    const modelUri = `s3://${bucket.bucketName}/models/${props.modelName}`;
    const vllm = generateTask.addContainer("vllm", {
      image: ecs.ContainerImage.fromRegistry(VLLM_IMAGE),
      // ワーカーが終わったらタスクを止めたいので、vLLM は essential にしない
      essential: false,
      gpuCount: 1,
      memoryReservationMiB: 10240,
      entryPoint: ["vllm", "serve"],
      // L4（24GB）向けの設定は docs/research_notes.md の「vLLM の設定（L4）」を参照。
      // KV キャッシュの FP8 は、A10G（Ampere）で使えるかを確かめていないので使わない（16k × 8 本なら FP16 でも収まる）
      command: [
        modelUri,
        "--load-format", "runai_streamer",
        "--served-model-name", SERVED_MODEL_NAME,
        "--max-model-len", "16384",
        "--max-num-seqs", "8",
        "--gpu-memory-utilization", "0.92",
        "--enable-chunked-prefill",
        "--max-num-batched-tokens", "4096",
        "--limit-mm-per-prompt", '{"image": 0, "audio": 0, "video": 0}',
        "--host", "127.0.0.1",
        "--port", "8000",
      ],
      environment: {
        AWS_REGION: this.region,
        // L4（8.9）と A10G（8.6）のどちらでも動くようにする
        TORCH_CUDA_ARCH_LIST: "8.6;8.9",
        // Bottlerocket の GPU ドライバがイメージの CUDA より古いときに備える（AWS のサンプルと同じ）
        VLLM_ENABLE_CUDA_COMPATIBILITY: "1",
        RUNAI_STREAMER_CONCURRENCY: "16",
        // 読み込み中にホストのメモリを使いすぎないようにする（xlarge は 16GB）
        RUNAI_STREAMER_MEMORY_LIMIT: String(4 * 1024 ** 3),
      },
      logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: "vllm" }),
    });
    const worker = generateTask.addContainer("pipeline", {
      image: pipelineImage,
      essential: true,
      memoryReservationMiB: 1024,
      environment: {
        ...pipelineEnv,
        DOPA_LLM_BACKEND: "vllm",
        DOPA_LLM_BASE_URL: "http://127.0.0.1:8000/v1",
        DOPA_LLM_MODEL: SERVED_MODEL_NAME,
        DOPA_LLM_CONCURRENCY: "8",
        // vLLM がモデルを読み込み終わるまで待つ上限（秒）
        DOPA_LLM_WAIT_SECONDS: "2400",
      },
      logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: "generate" }),
    });
    worker.addContainerDependencies({ container: vllm, condition: ecs.ContainerDependencyCondition.START });
    bucket.grantReadWrite(generateTask.taskRole, "materials/*");
    bucket.grantRead(generateTask.taskRole, "models/*");
    generateTask.addToTaskRolePolicy(dataApiPolicy);

    // ---- 音声タスク（Fargate） ----
    // VOICEVOX Engine（CPU 版）とワーカーを 1 つのタスクに並べ、ワーカーは localhost で VOICEVOX を呼ぶ

    const ttsTask = new ecs.FargateTaskDefinition(this, "TtsTask", {
      cpu: 4096,
      memoryLimitMiB: 8192,
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.X86_64,
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
    });
    const voicevox = ttsTask.addContainer("voicevox", {
      image: ecs.ContainerImage.fromRegistry(VOICEVOX_IMAGE),
      // ワーカーが終わったらタスクを止めたいので、VOICEVOX は essential にしない
      essential: false,
      logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: "voicevox" }),
    });
    const ttsWorker = ttsTask.addContainer("pipeline", {
      image: pipelineImage,
      essential: true,
      environment: {
        ...pipelineEnv,
        DOPA_VOICEVOX_URL: "http://127.0.0.1:50021",
        DOPA_VOICEVOX_WAIT_SECONDS: "600",
      },
      logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: "tts" }),
    });
    ttsWorker.addContainerDependencies({ container: voicevox, condition: ecs.ContainerDependencyCondition.START });
    bucket.grantReadWrite(ttsTask.taskRole, "materials/*");
    ttsTask.addToTaskRolePolicy(dataApiPolicy);

    // ---- 状態の書き込み（Lambda） ----
    // タスクが起動できなかった・途中で落ちたときは、パイプライン自身が状態を書けないので、ここで書く。
    // 処理中に資料が削除されていたら、パイプラインがそのあとに書いた S3 のファイルもここで消す

    const statusFunction = new lambda.Function(this, "MaterialStatus", {
      runtime: lambda.Runtime.PYTHON_3_13,
      handler: "material_status.handler",
      code: lambda.Code.fromAsset(path.join(here, "../lambda")),
      timeout: Duration.seconds(30),
      environment: { AMPLIFY_BACKEND_URL: props.backendUrl, BUCKET_NAME: bucket.bucketName },
      logGroup: new logs.LogGroup(this, "MaterialStatusLogs", {
        retention: logs.RetentionDays.TWO_WEEKS,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    statusFunction.addToRolePolicy(dataApiPolicy);
    bucket.grantRead(statusFunction, "materials/*");
    bucket.grantDelete(statusFunction, "materials/*");

    // ---- Step Functions ----

    // status を渡さなければ、状態は書かずに、資料が削除されていたときの片付けだけをさせる
    const setStatus = (id: string, status?: string, error?: string) =>
      tasks.LambdaInvoke.jsonata(this, id, {
        lambdaFunction: statusFunction,
        payload: sfn.TaskInput.fromObject({
          materialId: "{% $materialId %}",
          ...(status ? { status } : {}),
          stage: "{% $stage %}",
          // この実行より前のジョブと見分けるため
          executionStartedAt: "{% $states.context.Execution.StartTime %}",
          ...(error ? { error } : {}),
        }),
      })
        // Data API や S3 の一時的な失敗（混雑時の 503 など）でも、状態の書き込みと片付けを落とさないように、間を空けてやり直す。
        // 何度呼んでも結果は同じになるように Lambda を書いている
        .addRetry({ errors: [sfn.Errors.ALL], interval: Duration.seconds(5), maxAttempts: 3, backoffRate: 2 });

    const markFailed = setStatus("MarkFailed", "failed", "{% $states.input %}").next(
      new sfn.Fail(this, "Failed"),
    );

    const start = sfn.Pass.jsonata(this, "ReadKey", {
      comment: "materials/{material_id}/source.pdf から資料の id を取り出す",
      // stage は、いま走らせている段階（失敗したときに、どのジョブの失敗かを記録するため）。各タスクが成功したら次の段階にする。
      // relaunches は、起動できなかった生成タスクを起動し直した回数
      assign: { materialId: "{% $split($states.input.detail.object.key, '/')[1] %}", stage: "parse", relaunches: 0 },
    });

    const parse = tasks.EcsRunTask.jsonata(this, "Parse", {
      integrationPattern: sfn.IntegrationPattern.RUN_JOB,
      cluster,
      taskDefinition: parseTask,
      launchTarget: new tasks.EcsFargateLaunchTarget({ platformVersion: ecs.FargatePlatformVersion.LATEST }),
      subnets: { subnetType: ec2.SubnetType.PUBLIC },
      assignPublicIp: true,
      containerOverrides: [
        {
          containerDefinition: parseTask.defaultContainer!,
          command: ["dopa", "parse", "--material-id", "{% $materialId %}"],
        },
      ],
      taskTimeout: sfn.Timeout.duration(Duration.minutes(30)),
      assign: { stage: "generate" },
    });

    const generate = tasks.EcsRunTask.jsonata(this, "Generate", {
      integrationPattern: sfn.IntegrationPattern.RUN_JOB,
      cluster,
      taskDefinition: generateTask,
      launchTarget: new ManagedInstancesLaunchTarget(gpuCapacity),
      containerOverrides: [
        { containerDefinition: worker, command: ["dopa", "generate", "--material-id", "{% $materialId %}"] },
      ],
      // GPU の起動（10〜15 分）と生成（1 冊 1 時間弱の見込み）。容量不足で起動しないときもここで打ち切る
      taskTimeout: sfn.Timeout.duration(Duration.hours(3)),
      assign: { stage: "tts" },
    });
    // GPU の在庫がない AZ に当たると、タスクは起動できずにすぐ失敗する（StopCode が TaskFailedToStart）。
    // 待ってから起動し直すと、別の AZ のサブネットに当たったり、在庫が戻ったりする（合計で約 10 分待つ）。
    // コンテナが 0 以外の終了コードで止まったときも同じ States.TaskFailed になり、Retry では見分けられないので、
    // Catch で停止の理由を見て、起動できなかったときだけ起動し直す
    const relaunch = sfn.Wait.jsonata(this, "WaitToRelaunch", {
      time: sfn.WaitTime.duration(Duration.minutes(2)),
      assign: { relaunches: "{% $relaunches + 1 %}" },
    }).next(generate);
    const failedToStart = sfn.Choice.jsonata(this, "FailedToStart?")
      .when(
        sfn.Condition.jsonata(
          `{% $relaunches < 5 and ($states.input.Cause ? $contains($states.input.Cause, '"StopCode":"TaskFailedToStart"') : false) %}`,
        ),
        relaunch,
      )
      .otherwise(markFailed);
    generate.addCatch(failedToStart, { errors: ["States.ALL"] });

    // 投稿はもう表示されているので、音声で失敗しても MarkFailed は資料を ready に戻す
    const tts = tasks.EcsRunTask.jsonata(this, "Tts", {
      integrationPattern: sfn.IntegrationPattern.RUN_JOB,
      cluster,
      taskDefinition: ttsTask,
      launchTarget: new tasks.EcsFargateLaunchTarget({ platformVersion: ecs.FargatePlatformVersion.LATEST }),
      subnets: { subnetType: ec2.SubnetType.PUBLIC },
      assignPublicIp: true,
      containerOverrides: [
        { containerDefinition: ttsWorker, command: ["dopa", "tts", "--material-id", "{% $materialId %}"] },
      ],
      taskTimeout: sfn.Timeout.duration(Duration.hours(1)),
    });

    const generating = setStatus("MarkGenerating", "generating");
    // 資料は音声タスクが自分で「完了」にしているので、状態は渡さない。ここで呼ぶのは、音声の合成中に資料が削除されていたときに、
    // そのあとに書かれた音声を Lambda に消させるため（失敗した実行では MarkFailed が同じことをする）
    const cleanUp = setStatus("CleanUpIfDeleted");
    const done = new sfn.Succeed(this, "Done");

    // runTask.sync は、コンテナが 0 以外の終了コードで止まったときもステートを失敗させるので、Catch だけで拾える
    for (const task of [parse, generating, tts, cleanUp]) {
      task.addCatch(markFailed, { errors: ["States.ALL"] });
    }

    const definition = start.next(parse).next(generating).next(generate).next(tts).next(cleanUp).next(done);

    const stateMachine = new sfn.StateMachine(this, "Pipeline", {
      queryLanguage: sfn.QueryLanguage.JSONATA,
      definitionBody: sfn.DefinitionBody.fromChainable(definition),
      // 実行全体のタイムアウトは付けない。時間切れになると Catch を通らず、MarkFailed が資料を「失敗」にできないため。
      // どのステートも自分のタイムアウトで止まる
      logs: {
        destination: new logs.LogGroup(this, "PipelineLogs", {
          retention: logs.RetentionDays.TWO_WEEKS,
          removalPolicy: RemovalPolicy.DESTROY,
        }),
        level: sfn.LogLevel.ERROR,
      },
    });

    // ---- アップロード → パイプライン ----

    new events.Rule(this, "SourceUploaded", {
      eventPattern: {
        source: ["aws.s3"],
        detailType: ["Object Created"],
        detail: {
          bucket: { name: [bucket.bucketName] },
          object: { key: [{ wildcard: "materials/*/source.pdf" }] },
        },
      },
      targets: [new targets.SfnStateMachine(stateMachine)],
    });

    // ---- 費用の安全装置 ----

    if (props.budgetEmail) {
      new budgets.CfnBudget(this, "MonthlyBudget", {
        budget: {
          budgetName: "dopa-studyio-monthly",
          budgetType: "COST",
          timeUnit: "MONTHLY",
          budgetLimit: { amount: 30, unit: "USD" },
        },
        notificationsWithSubscribers: [
          {
            notification: {
              notificationType: "ACTUAL",
              comparisonOperator: "GREATER_THAN",
              threshold: 100,
              thresholdType: "PERCENTAGE",
            },
            subscribers: [{ subscriptionType: "EMAIL", address: props.budgetEmail }],
          },
        ],
      });
    }

    new CfnOutput(this, "BucketName", { value: bucket.bucketName });
    new CfnOutput(this, "ModelUri", { value: `${modelUri}/` });
    new CfnOutput(this, "LogGroupName", { value: logGroup.logGroupName });
    new CfnOutput(this, "StateMachineArn", { value: stateMachine.stateMachineArn });
  }
}

/**
 * Managed Instances のキャパシティプロバイダーでタスクを起動する（runTask では LaunchType を指定できない）。
 * CDK の EcsEc2LaunchTarget は、クラスターに EC2 の容量があることを前提にしていて使えない。
 */
class ManagedInstancesLaunchTarget implements tasks.IEcsLaunchTarget {
  constructor(private readonly capacity: ecs.ManagedInstancesCapacityProvider) {}

  bind(): tasks.EcsLaunchTargetConfig {
    return {
      parameters: {
        CapacityProviderStrategy: [{ CapacityProvider: this.capacity.capacityProviderName, Weight: 1 }],
      },
    };
  }
}

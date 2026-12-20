# Dopa Studyio

勉強したい本の PDF をアップロードすると、その内容から X 風の投稿と YouTube ショート風の解説動画を作り、フィードで流す勉強用ツール。
設計は [docs/design.md](docs/design.md) を参照。

## 必要なもの

- AWS アカウント（東京リージョンを使う）と、その認証情報（`aws login` など）
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)（`aws amplifygen3` が使える最新版）
- [Docker](https://www.docker.com/)（起動しておく）
- [mise](https://mise.jdx.dev/)（Node.js と uv は mise が入れる）

## デプロイ

```sh
mise trust     # このリポジトリの mise.toml を信頼する（初回だけ）
mise install   # Node.js と uv を入れる（初回だけ）
mise run deploy
```

`mise run deploy` は、何度実行してもよい（済んでいる手順は飛ばす）。初回は、始めに次のことをまとめて聞かれる。答えたあとは、終わるまで入力は要らない。

- Amplify のアプリ名。サイトの URL（`https://<アプリ名>.amplify.app`）になる
- 予算の通知先のメールアドレス（任意）。月の料金が $30 を超えたら知らせる
- GPU のクォータが足りないとき、上限緩和の申請を出すか
- サインインするユーザーのメールアドレスとパスワード（新規登録は閉じているので、ここで作る）
- 動画のキャラクターの立ち絵の素材（[ずんだもん](https://tachie.net/w/42HbZ2d4sf)・[四国めたん](https://tachie.net/w/4R0KurbGBy)、坂本アヒル氏）の利用規約に同意して、ダウンロードするか。断ると立ち絵は入れず、次に `mise run deploy` を実行したときにまた聞かれる

初回は、モデルの重み（約 16GB）のダウンロードとアップロードを含めて 30 分〜1 時間ほどかかる。

## タスク

| コマンド | すること |
|---|---|
| `mise run deploy` | AWS にデプロイする（Web・処理基盤・モデルの重み・サインインのユーザー） |
| `mise run user` | サインインするユーザーを追加する |
| `mise run characters` | 動画のキャラクターの立ち絵を、素材をダウンロードして作り、置く（`mise run deploy` も初回に行う）。置かなければ名前入りの丸を表示する |
| `mise run destroy` | AWS に作ったものをすべて消す（元に戻せない） |
| `mise run setup` | 依存パッケージを入れる |
| `mise run dev` | ローカルで動かす |
| `mise run check` | 型チェック・lint・テスト |

## 費用

- 生成には GPU インスタンス（g6.xlarge など）を使う。資料を処理するときだけ起動し、終わって 5 分たつと止まる。
- S3 には、モデルの重み（約 16GB）とアップロードした資料が残る。使わなくなったら `mise run destroy` で消す。

## 利用方針

本プロジェクトは、文書から個人学習向けの解説動画・クイズ動画を生成するためのツールです。
本ツールは、利用者自身が著作権を保有する文書、パブリックドメインの文書、適切な許諾を得た文書、または著作権法上認められる範囲で利用する文書を対象としています。
生成コンテンツの公開・配布・商用利用は一律に禁止しません。ただし、利用者は入力文書および生成コンテンツについて、必要な権利・許諾を確認し、適用される法令を遵守する責任があります。
本プロジェクトは第三者の著作権侵害を目的としておらず、そのような利用を推奨するものではありません。
本ツールのライセンスは Apache License 2.0 です。この利用方針はライセンスに追加の制限を課すものではありません。

## ライセンス

Copyright 2026 dahhonda

このリポジトリのコードは [Apache License 2.0](LICENSE) で公開する。

次のものはこのリポジトリのライセンスの対象ではなく、それぞれの条件に従う。

- **Remotion**（動画の描画と再生）: Apache License 2.0 ではなく、独自のライセンス。個人と小規模な組織は無料で使えるが、それ以外の企業は有料の Company License が要る。条件は [Remotion License](https://www.remotion.dev/docs/license) を参照。
- **VOICEVOX**（動画の音声）: [VOICEVOX のソフトウェア利用規約](https://voicevox.hiroshiba.jp/term/)と、キャラクターの[音源利用ガイドライン](https://zunko.jp/con_ongen_kiyaku.html)に従う。動画には「VOICEVOX:ずんだもん」「VOICEVOX:四国めたん」のクレジットを表示している。
- **キャラクターの立ち絵**（坂本アヒル氏の素材）: 利用規約があるので、このリポジトリには含めない。`mise run characters` が、利用規約への同意を確かめてからダウンロードする。
- **モデルの重みとコンテナイメージ**（Gemma 4・vLLM・VOICEVOX Engine）: このリポジトリには含めず、デプロイのときに Hugging Face と Docker Hub から取得する。

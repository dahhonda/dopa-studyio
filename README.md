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

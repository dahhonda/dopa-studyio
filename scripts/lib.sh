# mise-tasks/ のタスクが読み込む共通の関数（単独では実行しない）。

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/web"
INFRA="$ROOT/infra"

# 処理基盤（infra/bin/app.ts）は東京に固定している。Amplify の CLI も同じリージョンを使う
export AWS_REGION=ap-northeast-1
export AWS_DEFAULT_REGION=ap-northeast-1

STACK=DopaStudyio
# LLM の重みの Hugging Face のリポジトリ。S3 の置き場所（models/<リポジトリ名>/）も、deploy がここから決める
MODEL_REPO=cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
info() { printf '    %s\n' "$*"; }
warn() { printf '\033[33m[注意] %s\033[0m\n' "$*" >&2; }
die() {
  printf '\033[31m[エラー] %s\033[0m\n' "$*" >&2
  exit 1
}

# y と答えたときだけ成功する
confirm() {
  local answer
  read -r -p "$1 [y/N]: " answer
  [[ "$answer" == y || "$answer" == Y ]]
}

require_aws() {
  command -v aws >/dev/null || die "AWS CLI v2 が見つかりません。https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html から入れてください"
  aws amplifygen3 help >/dev/null 2>&1 || die "この AWS CLI では aws amplifygen3 が使えません。AWS CLI を最新版に更新してください"
  aws sts get-caller-identity >/dev/null 2>&1 || die "AWS の認証情報がありません。aws login などでサインインしてから、もう一度実行してください"
}

require_docker() {
  command -v docker >/dev/null || die "Docker が見つかりません。Docker Desktop などを入れてください"
  docker info >/dev/null 2>&1 || die "Docker が起動していません。起動してから、もう一度実行してください"
}

# web/amplify.jsonc のアプリ名
app_name() {
  [[ -f "$WEB/amplify.jsonc" ]] || die "web/amplify.jsonc がありません。先に mise run init を実行してください"
  local name
  name="$(sed -n 's/^  "name": "\(.*\)",$/\1/p' "$WEB/amplify.jsonc" | head -n 1)"
  [[ -n "$name" ]] || die "web/amplify.jsonc からアプリ名を読み取れませんでした（\"name\" の行の書き方を確かめてください）"
  printf '%s\n' "$name"
}

# 処理基盤のスタックの出力（BucketName など）。スタックがなければ空
stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text 2>/dev/null | grep -v '^None$' || true
}

# メールアドレスの形になっているか（打ち間違いでデプロイが途中で失敗しないよう、入力の段階で弾く）
valid_email() { [[ "$1" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:].]+$ ]]; }

# サインインのユーザーのメールアドレスとパスワードを聞き、SIGNIN_EMAIL・SIGNIN_PASSWORD に入れる。
# 作るのは create_signin_user（deploy では、聞くのは最初で、作るのはバックエンドができたあと）
ask_signin_user() {
  info "このアプリは自分専用なので、画面からの新規登録は閉じています。ここで作るユーザーでサインインします。"
  while true; do
    read -r -p "サインインのメールアドレス: " SIGNIN_EMAIL
    valid_email "$SIGNIN_EMAIL" && break
    warn "メールアドレスの形になっていません（例: me@example.com）"
  done
  local again
  while true; do
    read -r -s -p "パスワード（入力は表示されません）: " SIGNIN_PASSWORD
    echo
    read -r -s -p "もう一度: " again
    echo
    [[ -n "$SIGNIN_PASSWORD" && "$SIGNIN_PASSWORD" == "$again" ]] && break
    warn "パスワードが空か、2 回の入力が違います"
  done
}

create_signin_user() {
  step "サインインのユーザー（${SIGNIN_EMAIL}）を作る"
  # パスワードは、標準入力から渡すと対話で聞かれない
  printf '%s' "$SIGNIN_PASSWORD" |
    (cd "$WEB" && aws amplifygen3 backend user create --env production --email "$SIGNIN_EMAIL" --email-verified) ||
    return
  info "${SIGNIN_EMAIL} を作りました"
}

# 動画のキャラクターの立ち絵。ローカルの開発用の置き場所でもあり、S3 へはここから上げる
CHARACTERS_DIR="$ROOT/data/storage/assets/characters"

# 立ち絵には、VOICEVOX とは別に作者の利用規約があるので、リポジトリには含めない。
# scripts/make_characters.py が、規約への同意を確かめてから素材をダウンロードし、PNG にする（同意しなければ失敗する）
make_characters() {
  (cd "$ROOT" && uv run --quiet --script scripts/make_characters.py "$CHARACTERS_DIR")
}

upload_characters() {
  step "立ち絵を s3://$1/assets/characters/ に置く"
  aws s3 cp "$CHARACTERS_DIR" "s3://$1/assets/characters/" --recursive --exclude "*" --include "*.png" --only-show-errors
}

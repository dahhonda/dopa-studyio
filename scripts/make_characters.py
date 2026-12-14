# /// script
# requires-python = ">=3.13"
# dependencies = ["psd-tools>=1.10", "pillow>=11"]
# ///
"""動画のキャラクターの立ち絵を、立ち絵素材の配布サイトから取ってきて PNG にする。

使い方（リポジトリのルートで）: uv run --script scripts/make_characters.py <出力先のフォルダ>
mise run characters から呼ばれる。

- 素材（坂本アヒル氏の立ち絵素材。PSDTool 対応の PSD）は、作品の利用規約に同意してもらってからダウンロードする。
  素材はリポジトリに含めない。ダウンロードした zip は data/characters/ に置き、次からはそれを使う
- PSD の既定の表示に、表情などのレイヤーの切り替えを加えて合成し、透明な余白を切り詰める
- 動画のキャラの枠（幅 460・高さ 500、web/components/ShortVideo.tsx）と同じ縦横比で、上半身を切り出す
- ずんだもんは左に、めたんは右に立つので、向かい合って話しているように見えるよう、ずんだもんを左右反転する
"""

import hashlib
import io
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps
from psd_tools import PSDImage

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "characters"
FRAME_WIDTH, FRAME_HEIGHT = 460, 500
GUIDELINE = "https://zunko.jp/guideline.html"
SITE_TERMS = "https://tachie.net/terms"


@dataclass(frozen=True)
class Character:
    name: str
    title: str
    page: str
    sha256: str
    # 既定の表示から変えるレイヤー（グループ/…/レイヤー）。名前が * で始まる兄弟は 1 つだけ表示する（PSDTool の決まり）
    layers: tuple[str, ...]
    mirror: bool


CHARACTERS = (
    Character(
        name="zundamon",
        title="ずんだもん立ち絵素材（坂本アヒル）",
        page="https://tachie.net/w/42HbZ2d4sf",
        sha256="c0c04b4764d9a04f1bbf90dda477133f546aa75bbf97e9a370e37863b5aad21f",
        layers=("!眉/*普通眉", "!口/*ほあ"),  # 既定は怒り眉
        mirror=True,
    ),
    Character(
        name="metan",
        title="四国めたん立ち絵素材（坂本アヒル）",
        page="https://tachie.net/w/4R0KurbGBy",
        sha256="cfcb22ed5b1467cbaeec9b3951e2395b21e207fb06fac28aea6a47f39ef85a0f",
        layers=("!口/*ほほえみ", "*白ロリ服/!左腕/*普通"),  # 既定はマイクを持っている
        mirror=False,
    ),
)


def fetch(character: Character) -> bytes:
    """素材の zip を返す。初回は利用規約への同意を確かめてからダウンロードする。"""
    path = CACHE / f"{character.name}.zip"
    if not path.exists():
        print(f"\n{character.title}")
        print(f"  作品ページ: {character.page}")
        print("  作品の利用規約: 良識の範囲内で自由に利用できる。")
        print("                  公式の規約に準じての商用利用や、改変・加工しての利用も可能")
        print(f"  公式ガイドライン: {GUIDELINE}")
        print(f"  配布サイトの利用規約: {SITE_TERMS}")
        answer = input("  作品ページと上の規約を読み、同意してダウンロードしますか [y/N]: ")
        if answer.strip().lower() != "y":
            sys.exit("同意が得られなかったので、やめました")
        with urllib.request.urlopen(f"{character.page}/download", timeout=60) as response:
            data = response.read()
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != character.sha256:
        sys.exit(
            f"{path} の SHA-256 が作品ページのものと違います（{digest}）。"
            "素材が更新されたなら、ファイルを消してから、"
            "scripts/make_characters.py の sha256 とレイヤーを確かめてください"
        )
    return data


def open_psd(archive: bytes) -> PSDImage:
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".psd")]
        if len(names) != 1:
            sys.exit(f"zip の中に PSD が 1 つだけあるはずが、{len(names)} 個でした")
        return PSDImage.open(io.BytesIO(z.read(names[0])))


def show(psd: PSDImage, spec: str) -> None:
    """spec のレイヤー（と親）を表示し、名前が * で始まる兄弟は隠す。"""
    node = psd
    for name in spec.split("/"):
        matches = [child for child in node if child.name == name]
        if not matches:
            sys.exit(f"レイヤーが見つかりません: {spec}（{name}）")
        if name.startswith("*"):
            for sibling in node:
                if sibling.name.startswith("*"):
                    sibling.visible = False
        node = matches[0]
        node.visible = True


def render(character: Character, psd: PSDImage) -> Image.Image:
    for spec in character.layers:
        show(psd, spec)
    image = psd.composite(force=True)
    image = image.crop(image.getbbox())
    if character.mirror:
        image = ImageOps.mirror(image)
    width = image.width
    return image.crop((0, 0, width, round(width * FRAME_HEIGHT / FRAME_WIDTH)))


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("使い方: make_characters.py <出力先のフォルダ>")
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for character in CHARACTERS:
        image = render(character, open_psd(fetch(character)))
        image.save(out / f"{character.name}.png", optimize=True)
        print(f"{character.name}.png を作りました（{image.width}×{image.height}）")


if __name__ == "__main__":
    main()

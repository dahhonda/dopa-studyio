# /// script
# requires-python = ">=3.13"
# dependencies = ["pillow"]
# ///
"""アプリのアイコン（PWA・ホーム画面・タブ）を描いて書き出す。

使い方（web/ で）: uv run scripts/make_icons.py

図柄: 紫からピンクのグラデーションの上に、開いた本と稲妻（勉強とドーパミン）。
背景は角まで塗り、図柄は中央 6 割に収める。こうすると、OS が角を丸めたり円に切り抜いたりしても
（maskable）図柄が欠けない。
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024
TOP = (124, 58, 237)  # violet-600
BOTTOM = (236, 72, 153)  # pink-500
BOOK = (255, 255, 255)
SPINE = (221, 214, 254)  # violet-200
BOLT = (250, 204, 21)  # yellow-400
OUTLINE = (76, 29, 149)  # violet-900

WEB = Path(__file__).resolve().parent.parent


def draw() -> Image.Image:
    image = Image.new("RGB", (SIZE, SIZE))
    pixels = image.load()
    for y in range(SIZE):
        for x in range(SIZE):
            t = (x + y) / (2 * (SIZE - 1))
            pixels[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM, strict=True))
    d = ImageDraw.Draw(image)

    # 開いた本（左右のページ。綴じ目に向かって少し下がる）
    cx, top, bottom = SIZE // 2, 470, 760
    d.polygon([(250, top - 30), (cx - 12, top + 10), (cx - 12, bottom + 10), (250, bottom - 30)], fill=BOOK)
    d.polygon([(cx + 12, top + 10), (SIZE - 250, top - 30), (SIZE - 250, bottom - 30), (cx + 12, bottom + 10)], fill=BOOK)
    d.rectangle([cx - 12, top + 10, cx + 12, bottom + 10], fill=SPINE)
    for i in range(3):
        y = top + 70 + i * 60
        d.line([(300, y - 20), (cx - 60, y + 8)], fill=SPINE, width=14)
        d.line([(cx + 60, y + 8), (SIZE - 300, y - 20)], fill=SPINE, width=14)

    # 稲妻（本の上から飛び出す）
    bolt = [(560, 200), (400, 480), (500, 480), (440, 690), (640, 390), (530, 390), (610, 200)]
    d.polygon(bolt, fill=BOLT, outline=OUTLINE, width=14)
    return image


def main() -> None:
    big = draw()
    outputs = {
        "public/icons/icon-512.png": 512,
        "public/icons/icon-192.png": 192,
        "app/icon.png": 64,
        "app/apple-icon.png": 180,
    }
    for path, size in outputs.items():
        out = WEB / path
        out.parent.mkdir(parents=True, exist_ok=True)
        big.resize((size, size), Image.Resampling.LANCZOS).save(out, optimize=True)
        print(out.relative_to(WEB), size)


if __name__ == "__main__":
    main()

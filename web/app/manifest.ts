import type { MetadataRoute } from "next";

// ホーム画面に追加して、ネイティブのアプリと同じようにアイコンから起動できるようにする（PWA）。
// アイコンは scripts/make_icons.py で描いている。
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Dopa Studyio",
    short_name: "Dopa Studyio",
    description: "身につけたい内容だけが流れてくるタイムライン",
    lang: "ja",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#000000",
    theme_color: "#7c3aed",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}

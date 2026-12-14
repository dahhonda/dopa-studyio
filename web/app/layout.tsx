import type { Metadata, Viewport } from "next";
import { AuthGate } from "@/components/AuthGate";
import { TabBar } from "@/components/TabBar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dopa Studyio",
  description: "身につけたい内容だけが流れてくるタイムライン",
  // iOS でホーム画面に追加したときに、Safari の枠なしのアプリとして開く（マニフェストは app/manifest.ts）
  appleWebApp: { capable: true, title: "Dopa Studyio", statusBarStyle: "default" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#000000" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja" className="h-full antialiased">
      <body className="min-h-full bg-white text-zinc-900 dark:bg-black dark:text-zinc-100">
        <AuthGate>
          <main className="mx-auto min-h-screen max-w-xl border-zinc-200 pb-[calc(5rem+env(safe-area-inset-bottom))] sm:border-x dark:border-zinc-800">
            {children}
          </main>
          <TabBar />
        </AuthGate>
      </body>
    </html>
  );
}

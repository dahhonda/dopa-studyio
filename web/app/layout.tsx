import type { Metadata, Viewport } from "next";
import { AuthGate } from "@/components/AuthGate";
import { TabBar } from "@/components/TabBar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dopa Studyio",
  description: "身につけたい内容だけが流れてくるタイムライン",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja" className="h-full antialiased">
      <body className="min-h-full bg-white text-zinc-900 dark:bg-black dark:text-zinc-100">
        <AuthGate>
          <main className="mx-auto min-h-screen max-w-xl border-zinc-200 pb-20 sm:border-x dark:border-zinc-800">
            {children}
          </main>
          <TabBar />
        </AuthGate>
      </body>
    </html>
  );
}

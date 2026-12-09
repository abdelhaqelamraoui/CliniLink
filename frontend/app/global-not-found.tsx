import type { Metadata } from "next";
import { Geist } from "next/font/google";
import Link from "next/link";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import "./globals.css";

const geist = Geist({ variable: "--font-geist", subsets: ["latin"] });

export const metadata: Metadata = { title: "404 · CliniLink" };

// Shown for URLs outside /en and /ar, where there is no layout (and so no language) yet.
export default function GlobalNotFound() {
  return (
    <html lang="en" className={`${geist.variable} antialiased`}>
      <body className="grid min-h-dvh place-items-center px-4">
        <main className="flex flex-col items-center text-center">
          <Logo id="404" size="sm" />
          <p className="mt-10 text-6xl font-semibold tracking-[-0.03em] text-primary tabular-nums">404</p>
          <h1 className="mt-3 text-xl font-semibold">Page not found</h1>
          <p className="mt-1 text-fg-2" lang="ar" dir="rtl">الصفحة غير موجودة</p>
          <div className="mt-8 flex justify-center gap-2">
            <Button asChild><Link href="/en">Home</Link></Button>
            <Button asChild variant="outline"><Link href="/ar" lang="ar">الرئيسية</Link></Button>
          </div>
        </main>
      </body>
    </html>
  );
}

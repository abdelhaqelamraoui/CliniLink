import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Noto_Kufi_Arabic, Noto_Sans_Arabic } from "next/font/google";
import { Providers } from "@/components/providers";
import { localeInfo, locales } from "@/i18n/config";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import "../globals.css";

const geist = Geist({ variable: "--font-geist", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
// Arabic: Noto Sans Arabic for text (clear at small sizes), Noto Kufi Arabic for headings.
const notoArabic = Noto_Sans_Arabic({ variable: "--font-noto-arabic", subsets: ["arabic"], weight: ["400", "500", "600", "700"] });
const notoKufi = Noto_Kufi_Arabic({ variable: "--font-noto-kufi", subsets: ["arabic"], weight: ["500", "600", "700"] });

// Only /en and /ar exist; any other first segment is a 404.
export const dynamicParams = false;
export function generateStaticParams() {
  return locales.map((lang) => ({ lang }));
}

export async function generateMetadata(): Promise<Metadata> {
  const [locale, t] = await Promise.all([getLocale(), getDictionary()]);
  return {
    metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"),
    title: t.meta.title,
    description: t.meta.description,
    applicationName: "CliniLink",
    alternates: {
      canonical: `/${locale}`,
      languages: { en: "/en", ar: "/ar", "x-default": "/" },
    },
    openGraph: {
      title: t.meta.title,
      description: t.meta.description,
      siteName: "CliniLink",
      locale: locale === "ar" ? "ar_AR" : "en_US",
      type: "website",
    },
  };
}

export const viewport: Viewport = { themeColor: "#0b7a83" };

export default async function RootLayout({ children }: LayoutProps<"/[lang]">) {
  const locale = await getLocale();
  const dir = localeInfo[locale].dir;
  return (
    <html lang={locale} dir={dir} className={`${geist.variable} ${geistMono.variable} ${notoArabic.variable} ${notoKufi.variable} antialiased`}>
      <body className="flex min-h-dvh flex-col">
        <Providers dir={dir}>{children}</Providers>
      </body>
    </html>
  );
}

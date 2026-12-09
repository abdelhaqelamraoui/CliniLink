"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Button } from "@/components/ui/button";
import { localeInfo, locales, type Locale } from "@/i18n/config";
import { GlobeIcon } from "./icons";

/** Link to the same page in the other language. The proxy saves the choice in a cookie. */
export function LanguageSwitcher({ current, label, variant = "ghost" }: { current: Locale; label: string; variant?: "ghost" | "outline" }) {
  const pathname = usePathname();
  const rest = pathname.replace(/^\/[a-z]{2}(?=\/|$)/, "");
  const target = locales.find((l) => l !== current) ?? current;

  return (
    <Button asChild variant={variant} size="sm">
      <Link href={`/${target}${rest}`} hrefLang={target} lang={target} aria-label={`${label}: ${localeInfo[target].name}`}>
        <GlobeIcon />
        {localeInfo[target].name}
      </Link>
    </Button>
  );
}

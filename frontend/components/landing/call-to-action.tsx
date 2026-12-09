import Link from "next/link";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { ArrowIcon } from "../icons";
import { LogoMark } from "../logo";

export function CallToAction({ locale, t }: { locale: Locale; t: Dictionary["cta"] }) {
  return (
    <section id="get-started" className="py-24 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="relative isolate overflow-hidden rounded-3xl bg-linear-to-br from-primary to-[#0a5e78] px-6 py-16 text-center text-white shadow-pop sm:px-12 sm:py-20">
          <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(rgba(255,255,255,0.14)_1px,transparent_1px)] bg-size-[20px_20px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)]" />
          <LogoMark id="cta" className="absolute -end-16 -bottom-16 -z-10 size-72 rotate-12 opacity-[0.12]" />
          <h2 className="mx-auto max-w-2xl text-3xl font-bold tracking-[-0.03em] text-balance sm:text-[2.6rem] sm:leading-tight">{t.title}</h2>
          <p className="mx-auto mt-5 max-w-xl text-lg text-white/80">{t.subtitle}</p>
          <div className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Button asChild size="lg" variant="outline" className="group w-full border-transparent text-navy hover:bg-white/90 sm:w-auto">
              <Link href={`/${locale}/sign-up`}>
                {t.primary}
                <ArrowIcon className="transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="ghost" className="w-full text-white ring-1 ring-white/35 hover:bg-white/10 hover:text-white sm:w-auto">
              <Link href={`/${locale}/sign-in`}>{t.secondary}</Link>
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}

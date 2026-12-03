import Link from "next/link";
import { AlertIcon } from "@/components/icons";
import { Logo } from "@/components/logo";
import { buttonClass } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { homeFor } from "@/lib/access";
import { signOutAction } from "@/lib/auth-actions";
import { fill } from "@/lib/format";
import { getSession } from "@/lib/session";

export const metadata = { robots: { index: false } };

/** Shown (with status 403, by proxy.ts) when a signed-in user opens a page their role may not see. */
export default async function ForbiddenPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession()]);
  const a = t.auth;
  return (
    <main className="grid min-h-dvh place-items-center bg-slate-50 px-4">
      <div className="max-w-md text-center">
        <Logo id="forbidden" className="justify-center" />
        <span className="mx-auto mt-10 grid size-14 place-items-center rounded-full bg-rose-100 text-rose-700"><AlertIcon className="size-7" /></span>
        <h1 className="mt-4 text-2xl font-semibold text-slate-900">{a.forbiddenTitle}</h1>
        {session && <p className="mt-2 text-slate-600">{fill(a.forbiddenText, { role: t.roles[session.user.role] })}</p>}
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {session && <Link href={`/${locale}${homeFor(session.user.role)}`} className={buttonClass()}>{a.goHome}</Link>}
          <form action={signOutAction}>
            <input type="hidden" name="lang" value={locale} />
            <button type="submit" className={buttonClass({ variant: "secondary" })}>{a.switchAccount}</button>
          </form>
        </div>
      </div>
    </main>
  );
}

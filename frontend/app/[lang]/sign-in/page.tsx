import { redirect } from "next/navigation";
import { AuthLayout } from "@/components/auth/auth-layout";
import { SignInForm, type SignInError } from "@/components/auth/sign-in-form";
import { ArrowIcon, BuildingIcon, StethoscopeIcon, UserIcon } from "@/components/icons";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { readSession } from "@/lib/auth/session";
import { safeReturnPath } from "@/lib/auth/tokens";
import { areaForRole, areaHome } from "@/lib/session";

/** Development accounts created by user-auth-service (shared/dev/dev-accounts.json, `ms1-cli seed-dev`). */
const devAccounts = [
  { area: "/patient", key: "patient", email: "patient@clinilink.test", Icon: UserIcon },
  { area: "/doctor", key: "doctor", email: "doctor@clinilink.test", Icon: StethoscopeIcon },
  { area: "/admin", key: "admin", email: "admin@clinilink.test", Icon: BuildingIcon },
] as const;

export default async function SignInPage({ searchParams }: PageProps<"/[lang]/sign-in">) {
  const [locale, t, session, query] = await Promise.all([getLocale(), getDictionary(), readSession(), searchParams]);
  const returnTo = safeReturnPath(typeof query.returnTo === "string" ? query.returnTo : undefined) ?? undefined;
  if (session) redirect(returnTo ?? `/${locale}${areaHome[areaForRole(session.user.role)]}`);

  const a = t.auth;
  const error = typeof query.error === "string" && query.error in a.signInErrors ? (query.error as SignInError) : undefined;
  return (
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={a.signInTitle} subtitle={a.signInSubtitle}
      aside={
        <div className="self-center">
          <h2 className="text-lg font-semibold text-slate-900">{a.demoTitle}</h2>
          <p className="mt-1 text-slate-600">{a.demoSubtitle}</p>
          <ul className="mt-5 space-y-3">
            {devAccounts.map(({ area, key, email, Icon }) => (
              <li key={key}>
                <a href={`/api/auth/login?returnTo=${encodeURIComponent(`/${locale}${area}`)}`} className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-teal-300 hover:shadow-md hover:shadow-slate-900/5">
                  <span className="grid size-11 place-items-center rounded-xl bg-teal-50 text-teal-700"><Icon className="size-6" /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-slate-900">{a.demoAs[key]}</span>
                    <span className="block truncate text-sm text-slate-500" dir="ltr">{email}</span>
                  </span>
                  <ArrowIcon className="size-5 text-slate-400 rtl:-scale-x-100" />
                </a>
              </li>
            ))}
          </ul>
        </div>
      }>
      <SignInForm locale={locale} t={a} returnTo={returnTo} error={error} />
    </AuthLayout>
  );
}

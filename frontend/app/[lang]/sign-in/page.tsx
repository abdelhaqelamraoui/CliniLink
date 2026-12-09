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
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={a.signInTitle} subtitle={a.signInSubtitle} panel={a.panel}
      aside={
        <section>
          <div className="flex items-center gap-3 text-xs text-fg-3 before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
            {a.demoTitle}
          </div>
          <p className="mt-2 text-center text-xs text-fg-3">{a.demoSubtitle}</p>
          <ul className="mt-3 overflow-hidden rounded-xl border bg-background">
            {devAccounts.map(({ area, key, email, Icon }) => (
              <li key={key} className="not-first:border-t">
                <a href={`/api/auth/login?returnTo=${encodeURIComponent(`/${locale}${area}`)}`}
                  className="group flex items-center gap-3 px-4 py-3 transition-colors hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-none">
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary"><Icon className="size-4" /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{a.demoAs[key]}</span>
                    <span className="block truncate text-xs text-fg-3" dir="ltr">{email}</span>
                  </span>
                  <ArrowIcon className="size-4 text-fg-4 transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      }>
      <SignInForm locale={locale} t={a} returnTo={returnTo} error={error} />
    </AuthLayout>
  );
}

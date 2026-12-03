import { AuthLayout } from "@/components/auth/auth-layout";
import { SignInForm } from "@/components/auth/sign-in-form";
import { ArrowIcon, BuildingIcon, StethoscopeIcon, UserIcon, UsersIcon } from "@/components/icons";
import { Notice } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { safeNext } from "@/lib/access";
import { users } from "@/lib/api/mock-data";
import { demoSignInAction } from "@/lib/auth-actions";

export default async function SignInPage({ searchParams }: PageProps<"/[lang]/sign-in">) {
  const [locale, t, query] = await Promise.all([getLocale(), getDictionary(), searchParams]);
  const next = safeNext(typeof query.next === "string" ? query.next : null) ?? "";
  const a = t.auth;
  const demos = [
    { user: users.patient, label: a.demoAs.patient, Icon: UserIcon },
    { user: users.doctor, label: a.demoAs.doctor, Icon: StethoscopeIcon },
    { user: users.staff, label: a.demoAs.staff, Icon: UsersIcon },
    { user: users.admin, label: a.demoAs.admin, Icon: BuildingIcon },
    { user: users.superAdmin, label: a.demoAs.superAdmin, Icon: BuildingIcon },
  ];

  return (
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={a.signInTitle} subtitle={a.signInSubtitle}
      aside={
        <div className="self-center">
          <h2 className="text-lg font-semibold text-slate-900">{a.demoTitle}</h2>
          <p className="mt-1 text-slate-600">{a.demoSubtitle}</p>
          <ul className="mt-5 space-y-3">
            {demos.map(({ user, label, Icon }) => (
              <li key={user.id}>
                <form action={demoSignInAction}>
                  <input type="hidden" name="lang" value={locale} />
                  <input type="hidden" name="next" value={next} />
                  <input type="hidden" name="userId" value={user.id} />
                  <button type="submit" className="flex w-full items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4 text-start transition hover:border-teal-300 hover:shadow-md hover:shadow-slate-900/5 focus-visible:outline-2 focus-visible:outline-teal-600">
                    <span className="grid size-11 place-items-center rounded-xl bg-teal-50 text-teal-700"><Icon className="size-6" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold text-slate-900">{label}</span>
                      <span className="block truncate text-sm text-slate-500" dir="ltr">{user.email}</span>
                    </span>
                    <ArrowIcon className="size-5 text-slate-400 rtl:-scale-x-100" />
                  </button>
                </form>
              </li>
            ))}
          </ul>
        </div>
      }>
      {next && <div className="mb-4"><Notice tone="sky">{a.signInRequired}</Notice></div>}
      <SignInForm locale={locale} next={next} t={a} errors={t.common.errors} />
    </AuthLayout>
  );
}

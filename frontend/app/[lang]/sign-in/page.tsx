import Link from "next/link";
import { AuthLayout } from "@/components/auth/auth-layout";
import { SignInForm } from "@/components/auth/sign-in-form";
import { ArrowIcon, BuildingIcon, StethoscopeIcon, UserIcon } from "@/components/icons";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { users } from "@/lib/api/mock-data";

export default async function SignInPage() {
  const [locale, t] = await Promise.all([getLocale(), getDictionary()]);
  const a = t.auth;
  const demos = [
    { href: "/patient", label: a.demoAs.patient, email: users.patient.email, Icon: UserIcon },
    { href: "/doctor", label: a.demoAs.doctor, email: users.doctor.email, Icon: StethoscopeIcon },
    { href: "/admin", label: a.demoAs.admin, email: users.admin.email, Icon: BuildingIcon },
  ];
  return (
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={a.signInTitle} subtitle={a.signInSubtitle}
      aside={
        <div className="self-center">
          <h2 className="text-lg font-semibold text-slate-900">{a.demoTitle}</h2>
          <p className="mt-1 text-slate-600">{a.demoSubtitle}</p>
          <ul className="mt-5 space-y-3">
            {demos.map(({ href, label, email, Icon }) => (
              <li key={href}>
                <Link href={`/${locale}${href}`} className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-teal-300 hover:shadow-md hover:shadow-slate-900/5">
                  <span className="grid size-11 place-items-center rounded-xl bg-teal-50 text-teal-700"><Icon className="size-6" /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-slate-900">{label}</span>
                    <span className="block truncate text-sm text-slate-500" dir="ltr">{email}</span>
                  </span>
                  <ArrowIcon className="size-5 text-slate-400 rtl:-scale-x-100" />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      }>
      <SignInForm locale={locale} t={a} errors={t.common.errors} />
    </AuthLayout>
  );
}

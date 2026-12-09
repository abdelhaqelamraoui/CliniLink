import { redirect } from "next/navigation";
import { AuthLayout } from "@/components/auth/auth-layout";
import { SignInForm, type SignInError } from "@/components/auth/sign-in-form";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { readSession } from "@/lib/auth/session";
import { safeReturnPath } from "@/lib/auth/tokens";
import { areaForRole, areaHome } from "@/lib/session";

export default async function SignInPage({ searchParams }: PageProps<"/[lang]/sign-in">) {
  const [locale, t, session, query] = await Promise.all([getLocale(), getDictionary(), readSession(), searchParams]);
  const returnTo = safeReturnPath(typeof query.returnTo === "string" ? query.returnTo : undefined) ?? undefined;
  if (session) redirect(returnTo ?? `/${locale}${areaHome[areaForRole(session.user.role)]}`);

  const a = t.auth;
  const error = typeof query.error === "string" && query.error in a.signInErrors ? (query.error as SignInError) : undefined;
  return (
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={a.signInTitle} subtitle={a.signInSubtitle} panel={a.panel}>
      <SignInForm locale={locale} t={a} returnTo={returnTo} error={error} />
    </AuthLayout>
  );
}

import { AuthLayout } from "@/components/auth/auth-layout";
import { SignUpForm } from "@/components/auth/sign-up-form";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";

export default async function SignUpPage() {
  const [locale, t] = await Promise.all([getLocale(), getDictionary()]);
  return (
    <AuthLayout locale={locale} languageLabel={t.nav.language} title={t.auth.signUpTitle} subtitle={t.auth.signUpSubtitle}>
      <SignUpForm locale={locale} t={t.auth} errors={t.common.errors} />
    </AuthLayout>
  );
}

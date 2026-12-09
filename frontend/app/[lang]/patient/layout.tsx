import { connection } from "next/server";
import { AppShell } from "@/components/app/app-shell";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getSession, shellSession } from "@/lib/auth/session";

export default async function PatientLayout({ children }: LayoutProps<"/[lang]/patient">) {
  await connection(); // per-user data: render on each request, never at build time
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  return (
    <AppShell locale={locale} area="patient" session={await shellSession(session)} t={t}>
      {children}
    </AppShell>
  );
}

import { connection } from "next/server";
import { AppShell } from "@/components/app/app-shell";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { requireSession } from "@/lib/session";

export default async function DoctorLayout({ children }: LayoutProps<"/[lang]/doctor">) {
  await connection(); // per-user data: render on each request, never at build time
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/doctor")]);
  return (
    <AppShell locale={locale} area="doctor" user={session.user} t={t}>
      {children}
    </AppShell>
  );
}

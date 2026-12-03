import { connection } from "next/server";
import { AppShell } from "@/components/app/app-shell";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { requireSession } from "@/lib/session";

export default async function AdminLayout({ children }: LayoutProps<"/[lang]/admin">) {
  await connection(); // per-user data: render on each request, never at build time
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/admin")]);
  return (
    <AppShell locale={locale} area="admin" user={session.user} t={t}>
      {children}
    </AppShell>
  );
}

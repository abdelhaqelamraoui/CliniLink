import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Role } from "@/lib/api/types";
import { canManageUsers } from "@/lib/api/users";
import { fullName, type Session } from "@/lib/session";
import { AccountButton } from "../account/account-button";
import {
  BuildingIcon, CalendarIcon, ChartIcon, ClockIcon, HomeIcon, InfoIcon, LogOutIcon, QueueIcon, ReportIcon,
  SearchIcon, StethoscopeIcon, UsersIcon,
} from "../icons";
import { LanguageSwitcher } from "../language-switcher";
import { Logo } from "../logo";
import { SideNav, type NavItem } from "./side-nav";

export type ShellArea = "patient" | "doctor" | "admin";

function navItems(area: ShellArea, base: string, t: Dictionary["shell"]["nav"], role: Role): NavItem[] {
  if (area === "patient") {
    const n = t.patient;
    return [
      { href: `${base}/patient`, label: n.home, icon: <HomeIcon /> },
      { href: `${base}/patient/doctors`, label: n.doctors, icon: <SearchIcon /> },
      { href: `${base}/patient/appointments`, label: n.appointments, icon: <CalendarIcon /> },
      { href: `${base}/patient/queue`, label: n.queue, icon: <QueueIcon /> },
      { href: `${base}/patient/reports`, label: n.reports, icon: <ReportIcon /> },
    ];
  }
  if (area === "doctor") {
    const n = t.doctor;
    return [
      { href: `${base}/doctor`, label: n.today, icon: <HomeIcon /> },
      { href: `${base}/doctor/queue`, label: n.queue, icon: <QueueIcon /> },
      { href: `${base}/doctor/schedule`, label: n.schedule, icon: <ClockIcon /> },
      { href: `${base}/doctor/reports`, label: n.reports, icon: <ReportIcon /> },
    ];
  }
  const n = t.admin;
  return [
    { href: `${base}/admin`, label: n.overview, icon: <ChartIcon /> },
    { href: `${base}/admin/queues`, label: n.queues, icon: <QueueIcon /> },
    { href: `${base}/admin/doctors`, label: n.doctors, icon: <StethoscopeIcon /> },
    { href: `${base}/admin/facilities`, label: n.facilities, icon: <BuildingIcon /> },
    // Accounts: administrators only (STAFF may not read them).
    ...(canManageUsers(role) ? [{ href: `${base}/admin/users`, label: n.users, icon: <UsersIcon /> }] : []),
  ];
}

export function AppShell({ locale, area, session, t, children }: {
  locale: Locale;
  area: ShellArea;
  /** Without its token: it is handed to Client Components (see clientSession). */
  session: Session;
  t: Dictionary;
  children: ReactNode;
}) {
  const base = `/${locale}`;
  const name = fullName(session.user);
  const profileText = { profile: t.profile, accountStatus: t.accountStatus, roles: t.roles, common: t.common };

  return (
    <div className="min-h-dvh bg-slate-50 lg:flex">
      <aside className="sticky top-0 z-20 border-b border-slate-200 bg-white lg:flex lg:h-dvh lg:w-64 lg:shrink-0 lg:flex-col lg:border-e lg:border-b-0">
        <div className="flex h-16 items-center gap-3 px-4 lg:px-5">
          <Link href={base} aria-label="CliniLink" className="rounded-lg focus-visible:outline-2 focus-visible:outline-teal-600">
            <Logo id={`shell-${area}`} />
          </Link>
          <div className="ms-auto flex items-center gap-2 lg:hidden">
            <LanguageSwitcher current={locale} label={t.nav.language} />
            <AccountButton variant="icon" session={session} locale={locale} t={profileText} />
            <form action="/api/auth/logout" method="post">
              <button type="submit" aria-label={t.shell.signOut} className="grid size-9 place-items-center rounded-full text-slate-500 hover:bg-slate-100">
                <LogOutIcon className="size-5 rtl:-scale-x-100" />
              </button>
            </form>
          </div>
        </div>
        <p className="hidden px-6 pb-2 text-xs font-semibold uppercase tracking-wider text-slate-400 lg:block">{t.shell.areas[area]}</p>
        <SideNav items={navItems(area, base, t.shell.nav, session.user.role)} label={t.shell.mainMenu} />
        <div className="mt-auto hidden space-y-4 border-t border-slate-100 p-4 lg:block">
          <AccountButton variant="full" session={session} locale={locale} nameLabel={area === "doctor" ? `Dr. ${name}` : name} t={profileText} />
          <div className="flex items-center justify-between gap-2">
            <LanguageSwitcher current={locale} label={t.nav.language} />
            <form action="/api/auth/logout" method="post">
              <button type="submit" className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900">
                <LogOutIcon className="size-4 rtl:-scale-x-100" />
                {t.shell.signOut}
              </button>
            </form>
          </div>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-900 sm:px-8">
          <InfoIcon className="size-4 shrink-0" />
          {t.common.demoBanner}
        </p>
        <main className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-8">{children}</main>
      </div>
    </div>
  );
}

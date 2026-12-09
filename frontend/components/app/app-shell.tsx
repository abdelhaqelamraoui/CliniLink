import Link from "next/link";
import type { ReactNode } from "react";
import { Separator } from "@/components/ui/separator";
import { Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupLabel, SidebarHeader, SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { localeInfo, type Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Role } from "@/lib/api/types";
import { canManageUsers } from "@/lib/api/users";
import { fullName, type Session } from "@/lib/session";
import { AccountButton } from "../account/account-button";
import {
  BuildingIcon, CalendarIcon, ChartIcon, ClockIcon, HomeIcon, InfoIcon, QueueIcon, ReportIcon,
  KeyIcon, SearchIcon, StethoscopeIcon, UserIcon, UsersIcon,
} from "../icons";
import { LanguageSwitcher } from "../language-switcher";
import { Logo } from "../logo";
import { Crumbs, SideNav, type NavItem } from "./side-nav";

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
    ...(canManageUsers(role) ? [{
      href: `${base}/admin/users`, label: n.users, icon: <UsersIcon />,
      // Roles & permissions: super administrators only.
      children: role === "SUPER_ADMIN" ? [
        { href: `${base}/admin/users`, label: n.usersList, icon: <UserIcon /> },
        { href: `${base}/admin/users/roles`, label: n.roles, icon: <KeyIcon /> },
      ] : undefined,
    }] : []),
  ];
}

/**
 * Signed-in layout, after the design template's shell: a sidebar (logo, area menu, account) and a
 * main panel with a top bar (sidebar toggle, breadcrumb, language). On small screens the sidebar is
 * a sheet opened from the top bar.
 */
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
  const items = navItems(area, base, t.shell.nav, session.user.role);
  const rtl = localeInfo[locale].dir === "rtl";

  return (
    <SidebarProvider className="h-dvh min-h-0 overflow-hidden">
      <Sidebar side={rtl ? "right" : "left"}>
        <SidebarHeader>
          <Link href={base} aria-label="CliniLink"
            className="flex items-center rounded-md px-1.5 py-1 transition-colors hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring focus-visible:outline-none">
            <Logo id={`shell-${area}`} size="sm" />
          </Link>
        </SidebarHeader>
        <SidebarContent className="pt-2">
          <SidebarGroup>
            <SidebarGroupLabel>{t.shell.areas[area]}</SidebarGroupLabel>
            <SideNav items={items} label={t.shell.mainMenu} />
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter className="border-t border-sidebar-border">
          <AccountButton session={session} locale={locale} nameLabel={area === "doctor" ? `Dr. ${name}` : name}
            signOutLabel={t.shell.signOut} t={profileText} />
        </SidebarFooter>
      </Sidebar>

      <SidebarInset className="min-h-0 overflow-hidden">
        <header className="relative z-10 flex h-14 shrink-0 items-center gap-1.5 border-b bg-card ps-3 pe-3 sm:ps-4">
          <SidebarTrigger className="text-fg-2 rtl:-scale-x-100" />
          <Separator orientation="vertical" className="mx-1.5 data-[orientation=vertical]:h-4" />
          <Crumbs area={t.shell.areas[area]} items={items} />
          <div className="ms-auto flex items-center gap-1">
            <LanguageSwitcher current={locale} label={t.nav.language} />
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <p className="flex items-center gap-2 border-b border-transparent bg-[color-mix(in_srgb,var(--amber)_10%,transparent)] px-4 py-1.5 text-xs font-medium text-warning sm:px-6">
            <InfoIcon className="size-3.5 shrink-0" />
            {t.common.demoBanner}
          </p>
          <main className="mx-auto w-full max-w-[1160px] animate-rise space-y-6 px-4 pt-7 pb-16 sm:px-6">{children}</main>
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}

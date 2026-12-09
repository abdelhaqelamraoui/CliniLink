"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import type { Locale } from "@/i18n/config";
import { fullName, type Session } from "@/lib/session";
import { initials } from "@/lib/format";
import { PersonAvatar } from "../common/person-avatar";
import { LogOutIcon } from "../icons";
import { ProfileModal, type ProfileText } from "./profile-modal";

/**
 * The signed-in user at the foot of the sidebar: avatar, name and role (a click opens their
 * profile), and a sign-out button.
 */
export function AccountButton({ session, locale, nameLabel, signOutLabel, t }: {
  session: Session;
  locale: Locale;
  /** Name as shown ("Dr. Sara Haddad" in the doctor portal). */
  nameLabel?: string;
  signOutLabel: string;
  t: ProfileText;
}) {
  const [open, setOpen] = useState(false);
  const name = fullName(session.user);

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem className="flex items-center gap-1">
          <SidebarMenuButton size="lg" className="h-11 min-w-0 flex-1 gap-2.5 px-1.5" onClick={() => setOpen(true)} title={t.profile.open}>
            <PersonAvatar initials={initials(name)} size="md" />
            <span className="grid min-w-0 flex-1 leading-tight">
              <span className="truncate text-ui font-medium text-foreground">{nameLabel ?? name}</span>
              <span className="truncate text-xs text-fg-3">{t.roles[session.user.role]}</span>
            </span>
          </SidebarMenuButton>
          <form action="/api/auth/logout" method="post">
            <Button type="submit" variant="ghost-destructive" size="icon-sm" aria-label={signOutLabel} title={signOutLabel}>
              <LogOutIcon className="rtl:-scale-x-100" />
            </Button>
          </form>
        </SidebarMenuItem>
      </SidebarMenu>
      {open && <ProfileModal onClose={() => setOpen(false)} session={session} locale={locale} t={t} />}
    </>
  );
}

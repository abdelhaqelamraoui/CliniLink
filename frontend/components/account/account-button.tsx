"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import { fullName, type Session } from "@/lib/session";
import { initials } from "@/lib/format";
import { Avatar } from "../ui";
import { UserIcon } from "../icons";
import { ProfileModal, type ProfileText } from "./profile-modal";

/**
 * The signed-in user in the app shell. A click opens their profile.
 * `full`: avatar, name and role (side bar). `icon`: a round icon button (mobile header).
 */
export function AccountButton({ session, locale, nameLabel, variant, t }: {
  session: Session;
  locale: Locale;
  /** Name as shown ("Dr. Sara Haddad" in the doctor portal). */
  nameLabel?: string;
  variant: "full" | "icon";
  t: ProfileText;
}) {
  const [open, setOpen] = useState(false);
  const name = fullName(session.user);

  return (
    <>
      {variant === "icon" ? (
        <button type="button" onClick={() => setOpen(true)} aria-label={t.profile.open}
          className="grid size-9 place-items-center rounded-full text-slate-500 hover:bg-slate-100">
          <UserIcon className="size-5" />
        </button>
      ) : (
        <button type="button" onClick={() => setOpen(true)} title={t.profile.open}
          className="-m-2 flex w-[calc(100%+1rem)] items-center gap-3 rounded-2xl p-2 text-start transition hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-teal-600">
          <Avatar initials={initials(name)} className="size-9 text-sm" />
          <span className="min-w-0 leading-tight">
            <span className="block truncate text-sm font-semibold text-slate-900">{nameLabel ?? name}</span>
            <span className="block truncate text-xs text-slate-500">{t.roles[session.user.role]}</span>
          </span>
        </button>
      )}
      {open && <ProfileModal onClose={() => setOpen(false)} session={session} locale={locale} t={t} />}
    </>
  );
}

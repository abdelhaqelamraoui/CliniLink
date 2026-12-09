"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import {
  SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarMenuSub, SidebarMenuSubButton, SidebarMenuSubItem, useSidebar,
} from "@/components/ui/sidebar";

export interface NavItem {
  href: string;
  label: string;
  icon: ReactNode;
  /** Sub-pages listed under the item (each matches its own path exactly). */
  children?: Omit<NavItem, "children">[];
}

/** The area's home ("/en/patient") is active only on itself; other items also on their sub-pages. */
function activeIndex(items: NavItem[], pathname: string) {
  return items.findIndex((item, i) => (i === 0 ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`)));
}

/** Area navigation in the sidebar (a sheet on small screens, closed after a choice). */
export function SideNav({ items, label }: { items: NavItem[]; label: string }) {
  const pathname = usePathname();
  const { isMobile, setOpenMobile } = useSidebar();
  const active = activeIndex(items, pathname);
  const close = () => isMobile && setOpenMobile(false);

  return (
    <nav aria-label={label}>
      <SidebarMenu className="gap-px">
        {items.map((item, i) => {
          const isActive = i === active;
          const child = item.children?.find((c) => c.href === pathname);
          return (
            <SidebarMenuItem key={item.href}>
              <SidebarMenuButton asChild isActive={isActive && !item.children}>
                <Link href={item.children ? item.children[0].href : item.href}
                  aria-current={isActive && !item.children ? "page" : undefined} onClick={close}
                  className={isActive && item.children ? "font-semibold text-foreground" : undefined}>
                  {item.icon}
                  <span>{item.label}</span>
                </Link>
              </SidebarMenuButton>
              {item.children && (
                <SidebarMenuSub>
                  {item.children.map((c) => (
                    <SidebarMenuSubItem key={c.href}>
                      <SidebarMenuSubButton asChild isActive={c === child}>
                        <Link href={c.href} aria-current={c === child ? "page" : undefined} onClick={close}>
                          {c.icon}
                          <span>{c.label}</span>
                        </Link>
                      </SidebarMenuSubButton>
                    </SidebarMenuSubItem>
                  ))}
                </SidebarMenuSub>
              )}
            </SidebarMenuItem>
          );
        })}
      </SidebarMenu>
    </nav>
  );
}

/** Breadcrumb of the top bar: area, then the current section (and sub-page). */
export function Crumbs({ area, items }: { area: string; items: NavItem[] }) {
  const pathname = usePathname();
  const current = items[activeIndex(items, pathname)];
  const child = current?.children?.find((c) => c.href === pathname);
  const sep = <span aria-hidden="true" className="text-xs text-fg-4 max-sm:hidden">/</span>;
  return (
    <div className="flex min-w-0 items-center gap-2 text-ui text-fg-2">
      <span className="truncate max-sm:hidden">{area}</span>
      {current && (
        <>
          {sep}
          <span className={child ? "truncate max-sm:hidden" : "truncate font-medium text-foreground"}>{current.label}</span>
        </>
      )}
      {child && (
        <>
          {sep}
          <span className="truncate font-medium text-foreground">{child.label}</span>
        </>
      )}
    </div>
  );
}

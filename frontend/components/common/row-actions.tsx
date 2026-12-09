"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/** Colour of an action, by what it does: neutral (view), primary (edit), success, warning, danger (remove, disable). */
export type ActionTone = "neutral" | "primary" | "success" | "warning" | "danger";

const tones: Record<ActionTone, string> = {
  neutral: "text-fg-3 hover:bg-surface-2 hover:text-foreground",
  primary: "text-primary hover:bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] hover:text-primary-hover",
  success: "text-success hover:bg-[color-mix(in_srgb,var(--green)_11%,transparent)]",
  warning: "text-warning hover:bg-[color-mix(in_srgb,var(--amber)_12%,transparent)]",
  danger: "text-danger hover:bg-[color-mix(in_srgb,var(--red)_10%,transparent)]",
};

/** The actions of a table row or a card, aligned at the end. */
export function RowActions({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("flex items-center justify-end gap-0.5", className)}>{children}</div>;
}

/**
 * An icon button with a tooltip. The label is also its accessible name. Give `href` for a link
 * (`external` opens it in a new tab), `onClick` for an action.
 */
export function IconAction({ label, icon, tone = "neutral", onClick, href, external, disabled }: {
  label: string;
  icon: ReactNode;
  tone?: ActionTone;
  onClick?: () => void;
  href?: string;
  external?: boolean;
  disabled?: boolean;
}) {
  const className = cn("size-8 rounded-lg [&_svg]:size-[17px]", tones[tone]);
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        {href && !disabled ? (
          <Button asChild variant="ghost" size="icon-sm" className={className}>
            <Link href={href} aria-label={label} {...(external ? { target: "_blank", rel: "noopener" } : {})}>{icon}</Link>
          </Button>
        ) : (
          <Button type="button" variant="ghost" size="icon-sm" className={className} onClick={onClick} disabled={disabled} aria-label={label}>
            {icon}
          </Button>
        )}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

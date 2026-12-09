import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** The template's .empty-state: a faint glyph, a title and an optional action, centred. */
export function EmptyState({ icon, title, text, action, size = "md" }: {
  icon?: ReactNode;
  title: string;
  text?: string;
  action?: ReactNode;
  size?: "sm" | "md";
}) {
  return (
    <div className={cn("flex flex-col items-center gap-1.5 text-center", size === "sm" ? "px-4 py-7" : "px-6 py-14")}>
      {icon && <span className="mb-1 grid place-items-center text-fg-4 [&_svg]:size-7">{icon}</span>}
      <p className="text-base font-semibold">{title}</p>
      {text && <p className="max-w-[340px] text-ui text-fg-2">{text}</p>}
      {action && <div className="mt-2.5">{action}</div>}
    </div>
  );
}

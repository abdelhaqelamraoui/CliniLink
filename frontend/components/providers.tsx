"use client";

import type { ReactNode } from "react";
import { Direction } from "radix-ui";
import { TooltipProvider } from "@/components/ui/tooltip";

/** Radix primitives (menus, tooltips, sheets) follow the page direction: rtl for Arabic. */
export function Providers({ dir, children }: { dir: "ltr" | "rtl"; children: ReactNode }) {
  return (
    <Direction.Provider dir={dir}>
      <TooltipProvider delayDuration={350}>{children}</TooltipProvider>
    </Direction.Provider>
  );
}

"use client";

import type { ReactNode } from "react";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

/**
 * A shadcn Dialog with the app's usual layout: title and description, a scrolling body, buttons at
 * the bottom. The parent owns `open`; `onClose` is called for Esc, the close button and the backdrop.
 */
export function Modal({ open, onClose, title, description, closeLabel, children, footer, size = "md" }: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  /** Accessible name of the close button ("Close"). */
  closeLabel: string;
  children: ReactNode;
  /** Buttons, shown at the bottom. */
  footer?: ReactNode;
  size?: "md" | "lg";
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogContent closeLabel={closeLabel} className={cn(size === "lg" ? "sm:max-w-[680px]" : "sm:max-w-[520px]")}
        // Without a description Radix warns unless it is told there is none.
        {...(description ? {} : { "aria-describedby": undefined })}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <DialogBody>{children}</DialogBody>
        {footer && <DialogFooter>{footer}</DialogFooter>}
      </DialogContent>
    </Dialog>
  );
}

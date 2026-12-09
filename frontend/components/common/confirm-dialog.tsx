"use client";

import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Modal } from "./modal";
import { Notice } from "./notice";

/** Asks before an action that removes or disables something. */
export function ConfirmDialog({ title, text, confirmLabel, cancelLabel, closeLabel, busy, error, tone = "danger", onConfirm, onClose }: {
  title: string;
  text: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  closeLabel: string;
  busy?: boolean;
  error?: string | null;
  tone?: "danger" | "primary";
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Modal open onClose={onClose} title={title} closeLabel={closeLabel}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={busy}>{cancelLabel}</Button>
          <Button variant={tone === "danger" ? "destructive" : "default"} onClick={onConfirm} disabled={busy}>{confirmLabel}</Button>
        </>
      }>
      <p className="text-fg-2">{text}</p>
      {error && <Notice tone="destructive">{error}</Notice>}
    </Modal>
  );
}

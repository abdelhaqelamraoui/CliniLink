"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { XIcon } from "../icons";

/**
 * Modal window on the native <dialog> element: the browser keeps the focus inside, Esc closes
 * it and the page behind cannot be used. Clicking the backdrop closes it too.
 * The parent owns `open`; `onClose` is called for Esc, the close button and the backdrop.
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
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      // Esc: keep `open` in the parent's hands.
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      // A click on the dialog itself (not its content) is a click on the backdrop.
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}
      className={`m-auto w-[calc(100%-2rem)] rounded-3xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl shadow-slate-900/10 backdrop:bg-slate-900/40 backdrop:backdrop-blur-[2px] ${size === "lg" ? "max-w-2xl" : "max-w-lg"}`}
    >
      {open && (
        <div className="flex max-h-[calc(100dvh-2rem)] flex-col">
          <header className="flex items-start gap-4 border-b border-slate-100 px-6 py-5">
            <div className="min-w-0 flex-1">
              <h2 id={titleId} className="text-lg font-semibold tracking-tight text-slate-900">{title}</h2>
              {description && <p id={descriptionId} className="mt-1 text-sm text-slate-600">{description}</p>}
            </div>
            <button type="button" onClick={onClose} aria-label={closeLabel}
              className="-me-2 -mt-1 grid size-9 shrink-0 place-items-center rounded-full text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-teal-600">
              <XIcon className="size-5" />
            </button>
          </header>
          <div className="overflow-y-auto px-6 py-5">{children}</div>
          {footer && <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 bg-slate-50/60 px-6 py-4">{footer}</footer>}
        </div>
      )}
    </dialog>
  );
}

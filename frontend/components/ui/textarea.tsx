import * as React from "react"
import { cn } from "cn"

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "flex field-sizing-content min-h-[72px] w-full resize-y rounded-md border px-2.5 py-2 leading-normal border-border-strong bg-card text-sm shadow-none transition-[border-color,box-shadow] duration-150 outline-none placeholder:text-fg-3 hover:border-[color-mix(in_srgb,var(--border-strong)_60%,var(--text-3))] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/15 disabled:cursor-not-allowed disabled:bg-surface-2 disabled:opacity-70 aria-invalid:border-destructive",
        className
      )}
      {...props}
    />
  )
}

export { Textarea }

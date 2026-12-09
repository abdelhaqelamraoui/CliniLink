import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"
import { Slot } from "radix-ui"

/* The template's .badge: 20px high, 5px radius, a soft tint per status colour. */
const badgeVariants = cva(
  "inline-flex h-6 w-fit shrink-0 items-center justify-center gap-1.5 overflow-hidden rounded-md border px-2 text-xs font-medium whitespace-nowrap transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 [&>svg]:pointer-events-none [&>svg]:size-3.5",
  {
    variants: {
      variant: {
        default: "border-border bg-surface-2 text-fg-2",
        accent: "border-transparent bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary",
        green: "border-transparent bg-[color-mix(in_srgb,var(--green)_11%,transparent)] text-success",
        amber: "border-transparent bg-[color-mix(in_srgb,var(--amber)_12%,transparent)] text-warning",
        red: "border-transparent bg-[color-mix(in_srgb,var(--red)_10%,transparent)] text-danger",
        blue: "border-transparent bg-[color-mix(in_srgb,var(--blue)_10%,transparent)] text-info",
        violet: "border-transparent bg-[color-mix(in_srgb,var(--violet)_11%,transparent)] text-violet",
        teal: "border-transparent bg-[color-mix(in_srgb,var(--teal)_11%,transparent)] text-teal",
        solid: "border-transparent bg-primary text-primary-foreground",
        outline: "border-border bg-transparent text-foreground",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

function Badge({
  className,
  variant = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"span"> &
  VariantProps<typeof badgeVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "span"

  return (
    <Comp
      data-slot="badge"
      data-variant={variant}
      className={cn(badgeVariants({ variant }), className)}
      {...props}
    />
  )
}

export { Badge, badgeVariants }

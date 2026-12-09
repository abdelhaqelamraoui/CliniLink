import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"
import { Slot } from "radix-ui"

/* Buttons: 36px tall by default, 14px label, press feedback; icon buttons are square. */
const buttonVariants = cva(
  "relative inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md border border-transparent text-ui font-medium whitespace-nowrap transition-[background-color,border-color,color,box-shadow,transform] duration-150 select-none outline-none focus-visible:ring-[3px] focus-visible:ring-ring/30 active:not-disabled:scale-[0.97] disabled:pointer-events-none disabled:opacity-45 disabled:shadow-none aria-invalid:border-destructive [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg]:opacity-90 [&_svg:not([class*='size-'])]:size-4 motion-reduce:active:not-disabled:scale-100",
  {
    variants: {
      variant: {
        default:
          "bg-primary text-primary-foreground shadow-[inset_0_-1px_0_rgba(0,0,0,0.12)] hover:bg-primary-hover active:bg-[color-mix(in_srgb,var(--primary-hover)_88%,var(--foreground))]",
        destructive:
          "bg-destructive text-white shadow-[inset_0_-1px_0_rgba(0,0,0,0.12)] hover:bg-[color-mix(in_srgb,var(--destructive)_88%,var(--foreground))]",
        outline:
          "border-border-strong bg-card text-foreground shadow-xs hover:bg-surface-2 active:bg-surface-3 active:shadow-none",
        secondary:
          "bg-surface-2 text-foreground hover:bg-surface-3",
        ghost:
          "text-fg-2 hover:bg-surface-2 hover:text-foreground active:bg-surface-3",
        "ghost-destructive":
          "text-destructive hover:bg-[color-mix(in_srgb,var(--destructive)_10%,transparent)]",
        link: "h-auto! px-0! text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-3.5",
        xs: "h-7 gap-1 rounded-sm px-2 text-xs [&_svg:not([class*='size-'])]:size-3.5",
        sm: "h-8 px-2.5 text-xs",
        lg: "h-11 gap-2 px-5 text-sm",
        icon: "size-9 text-fg-2",
        "icon-xs": "size-7 rounded-sm [&_svg:not([class*='size-'])]:size-3.5",
        "icon-sm": "size-8",
        "icon-lg": "size-11",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
  }) {
  const Comp = asChild ? Slot.Root : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }

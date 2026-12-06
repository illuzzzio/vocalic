import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl px-4 text-sm font-medium transition duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-gradient-to-b from-white to-zinc-300 text-black shadow-lg shadow-white/10 hover:-translate-y-0.5 hover:brightness-110",
        outline: "border border-white/20 bg-white/[.04] text-white hover:border-white/40 hover:bg-white/10",
        ghost: "text-zinc-300 hover:bg-white/[.08] hover:text-white",
        danger: "border border-white/20 bg-white/[.04] text-white hover:bg-white/10"
      },
      size: { default: "h-10", sm: "h-8 px-3 text-xs", lg: "h-11 px-5" }
    },
    defaultVariants: { variant: "default", size: "default" }
  }
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, ...props }, ref) => (
  <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
));
Button.displayName = "Button";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
    "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-[color,background-color,border-color,box-shadow,transform] disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 shrink-0 [&_svg]:shrink-0 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background active:scale-[0.98] motion-reduce:transition-none motion-reduce:active:scale-100 cursor-pointer",
    {
        variants: {
            variant: {
                default:
                    "bg-primary text-primary-foreground hover:bg-primary/90",
                destructive:
                    "bg-destructive text-destructive-foreground hover:bg-destructive/90",
                outline:
                    "border border-input bg-card text-foreground hover:bg-muted",
                secondary:
                    "bg-secondary text-secondary-foreground hover:bg-secondary/70",
                accent:
                    "bg-brass text-brass-foreground hover:bg-brass/90",
                ghost: "hover:bg-muted hover:text-foreground",
                link: "text-primary underline-offset-4 hover:underline",
            },
            size: {
                default: "h-9 px-4 py-2 has-[>svg]:px-3 [@media(pointer:coarse)]:h-11",
                sm: "h-8 gap-1.5 px-3 has-[>svg]:px-2.5 text-xs [@media(pointer:coarse)]:h-11",
                lg: "h-11 px-6 has-[>svg]:px-4",
                icon: "size-9 [@media(pointer:coarse)]:size-11",
            },
        },
        defaultVariants: {
            variant: "default",
            size: "default",
        },
    }
);

function Button({
    className,
    variant,
    size,
    asChild = false,
    loading = false,
    disabled,
    ...props
}: React.ComponentProps<"button"> &
    VariantProps<typeof buttonVariants> & {
        asChild?: boolean;
        /** Disables the button and sets aria-busy while an action is in flight. */
        loading?: boolean;
    }) {
    const Comp = asChild ? Slot : "button";
    return (
        <Comp
            data-slot="button"
            className={cn(buttonVariants({ variant, size, className }))}
            {...(loading ? { "aria-busy": true } : {})}
            {...(asChild ? {} : { disabled: disabled || loading })}
            {...props}
        />
    );
}

export { Button, buttonVariants };

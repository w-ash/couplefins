import type { ComponentPropsWithoutRef, ElementType, ReactNode } from "react";
import { cn } from "@/lib/cn";

type CardElement = "div" | "section" | "form" | "aside" | "li";

const PADDINGS = {
  default: "p-6",
  compact: "p-4",
  none: "p-0",
} as const;

type CardProps<T extends CardElement = "div"> = {
  children: ReactNode;
  as?: T;
  padding?: keyof typeof PADDINGS;
} & ComponentPropsWithoutRef<T>;

/** A raised surface. Set its padding with `padding`; a padding class has no effect. */
export function Card<T extends CardElement = "div">({
  children,
  as,
  padding = "default",
  className,
  ...props
}: CardProps<T>) {
  const Tag = (as ?? "div") as ElementType;
  return (
    <Tag
      className={cn(
        "rounded-xl border border-border bg-card shadow-sm",
        PADDINGS[padding],
        className,
      )}
      {...props}
    >
      {children}
    </Tag>
  );
}

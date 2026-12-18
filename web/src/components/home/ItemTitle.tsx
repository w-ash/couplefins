import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { cn } from "@/lib/cn";

/** An item's title, linked to its page when it has one; a trailing chevron marks the link. */
export function ItemTitle({
  path,
  className,
  children,
}: {
  path: string | null;
  className?: string;
  children: ReactNode;
}) {
  const text = cn(className, "text-foreground");
  if (!path) return <span className={text}>{children}</span>;
  return (
    <Link to={path} className={cn(text, "underline-offset-2 hover:underline")}>
      {children}
      <ChevronRight
        className="inline size-4 align-text-bottom text-icon-muted"
        aria-hidden
      />
    </Link>
  );
}

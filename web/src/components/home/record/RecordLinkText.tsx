import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { cn } from "@/lib/cn";
import { homeLinkClass } from "@/lib/input-styles";
import {
  isPlainClick,
  type RecordLink,
  recordPath,
  useOpenRecord,
} from "./record";

/**
 * A link to a record inside a record: a plain click opens it in the panel (or, on a
 * page, the panel beside it); a modified click opens its page in a new tab.
 */
export function RecordLinkText({
  link,
  plain = false,
  title,
  className,
  children,
}: {
  link: RecordLink;
  /** Without the Home link's underline, as a list row's title. */
  plain?: boolean;
  /** The full words, where the link's words may be cut. */
  title?: string;
  className?: string;
  children: ReactNode;
}) {
  const open = useOpenRecord();
  const location = useLocation();
  const path = recordPath(link);
  if (!path) return <span className={className}>{children}</span>;
  return (
    <Link
      to={path}
      state={{ background: location, depth: 0 }}
      title={title}
      className={cn(!plain && homeLinkClass, className)}
      onClick={(e) => {
        if (!open || !isPlainClick(e)) return;
        e.preventDefault();
        open(link);
      }}
    >
      {children}
    </Link>
  );
}

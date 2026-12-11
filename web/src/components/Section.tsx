import type { LucideIcon } from "lucide-react";
import { type ReactNode, useId } from "react";
import { Card } from "@/components/Card";
import { SectionHeader } from "@/components/SectionHeader";
import { cn } from "@/lib/cn";

/** A card that is a labelled region: its header, then its content. */
export function Section({
  id,
  title,
  description,
  meta,
  action,
  icon,
  example,
  padding,
  className,
  children,
}: {
  /** The heading's id, for a link or test that names it; generated when left out. */
  id?: string;
  title: string;
  description?: string;
  meta?: ReactNode;
  action?: ReactNode;
  icon?: LucideIcon;
  example?: boolean;
  padding?: "default" | "compact" | "none";
  className?: string;
  children: ReactNode;
}) {
  const generatedId = useId();
  const headingId = id ?? generatedId;
  return (
    <Card
      as="section"
      aria-labelledby={headingId}
      padding={padding}
      className={className}
    >
      <SectionHeader
        id={headingId}
        title={title}
        description={description}
        meta={meta}
        action={action}
        icon={icon}
        example={example}
      />
      {children}
    </Card>
  );
}

/** The line a section shows when it has nothing to list. */
export function SectionEmpty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

/** A section's rows, divided by hairlines. */
export function SectionList({
  ordered = false,
  id,
  className,
  children,
}: {
  ordered?: boolean;
  id?: string;
  className?: string;
  children: ReactNode;
}) {
  const List = ordered ? "ol" : "ul";
  return (
    <List id={id} className={cn("divide-y divide-border-muted", className)}>
      {children}
    </List>
  );
}

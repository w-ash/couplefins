import { AlertTriangle, CircleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type BannerTone = "warning" | "destructive";

const tones: Record<
  BannerTone,
  { box: string; title: string; body: string; icon: LucideIcon }
> = {
  warning: {
    box: "border-warning-border bg-warning-muted",
    title: "text-warning",
    body: "text-warning-muted-foreground",
    icon: AlertTriangle,
  },
  destructive: {
    box: "border-destructive-border bg-destructive-muted",
    title: "text-destructive-muted-foreground",
    body: "text-destructive-muted-foreground",
    icon: CircleAlert,
  },
};

/** A notice box: an icon and a title line, then any detail below it. */
export function Banner({
  tone,
  title,
  icon,
  role,
  className,
  children,
}: {
  tone: BannerTone;
  title: ReactNode;
  icon?: LucideIcon;
  role?: "alert" | "status";
  className?: string;
  children?: ReactNode;
}) {
  const style = tones[tone];
  const Icon = icon ?? style.icon;
  return (
    <div
      role={role}
      className={cn("rounded-lg border p-3", style.box, className)}
    >
      <p
        className={cn(
          "flex items-start gap-1.5 font-medium text-sm",
          style.title,
        )}
      >
        <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
        {title}
      </p>
      {children && (
        <div className={cn("mt-2 text-sm", style.body)}>{children}</div>
      )}
    </div>
  );
}

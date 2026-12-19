import { useEffect, useState } from "react";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { cn } from "@/lib/cn";

/**
 * A bar filled to `pct` percent. The default size grows to its value on mount; `sm`
 * (6 px, for table cells and group headers) and reduced motion draw it at once.
 */
export function ProgressBar({
  pct,
  barColor = "bg-primary",
  showLabel = false,
  size = "default",
}: {
  pct: number;
  barColor?: string;
  showLabel?: boolean;
  size?: "default" | "sm";
}) {
  const reduceMotion = useMediaQuery("(prefers-reduced-motion: reduce)");
  const still = size === "sm" || reduceMotion;
  const [mounted, setMounted] = useState(still);
  useEffect(() => {
    requestAnimationFrame(() => setMounted(true));
  }, []);
  const height = size === "sm" ? "h-1.5" : "h-2";

  return (
    <div className="flex items-center gap-2">
      <div
        className={cn(
          "flex-1 rounded-full",
          size === "sm" ? "bg-border" : "bg-muted",
          height,
        )}
      >
        <div
          className={cn(
            "rounded-full",
            height,
            !still && "transition-[width] duration-500 ease-out",
            barColor,
          )}
          style={{ width: mounted ? `${Math.min(pct, 100)}%` : "0%" }}
        />
      </div>
      {showLabel && (
        <span className="w-8 text-right text-xs tabular-nums text-muted-foreground">
          {Math.round(pct)}%
        </span>
      )}
    </div>
  );
}

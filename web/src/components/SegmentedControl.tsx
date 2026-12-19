import {
  type ReactNode,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { cn } from "@/lib/cn";

interface SegmentedControlProps<T extends string> {
  options: Array<{
    value: T;
    label: string;
    icon?: ReactNode;
    /** A figure after the label, as a view's row count. */
    count?: number | string;
  }>;
  value: T;
  /** The group's accessible name. */
  label?: string;
  onChange: (value: T) => void;
  size?: "sm" | "default";
  shape?: "rounded" | "pill";
  /** "underline": a line under the chosen option, 44 px options that scroll sideways (the phone's view strip). */
  variant?: "fill" | "underline";
}

const shapeClasses = {
  rounded: "rounded-lg",
  pill: "rounded-full",
} as const;

const sizeClasses = {
  sm: "py-1.5 text-xs",
  default: "py-1.5 text-sm",
} as const;

export function SegmentedControl<T extends string>({
  options,
  value,
  label,
  onChange,
  size = "default",
  shape = "rounded",
  variant = "fill",
}: SegmentedControlProps<T>) {
  const groupName = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const labelRefs = useRef<Map<T, HTMLLabelElement>>(new Map());
  const [indicator, setIndicator] = useState<{
    left: number;
    width: number;
  } | null>(null);

  const underline = variant === "underline";
  const shapeClass = underline ? "rounded-md" : shapeClasses[shape];
  const sizeClass = underline ? "min-h-11 text-sm" : sizeClasses[size];

  // The underline strip fades its right edge while more tabs are past it.
  const [more, setMore] = useState(false);

  // Measure and position the sliding indicator, and whether tabs run past the edge
  const updateIndicator = useCallback(() => {
    const box = containerRef.current;
    if (box) setMore(box.scrollLeft + box.clientWidth < box.scrollWidth - 1);
    const el = labelRefs.current.get(value);
    if (!el) return;
    setIndicator({ left: el.offsetLeft, width: el.offsetWidth });
  }, [value]);

  useEffect(() => {
    updateIndicator();
  }, [updateIndicator]);

  // Re-measure on resize
  useEffect(() => {
    if (typeof ResizeObserver === "undefined" || !containerRef.current) return;
    const observer = new ResizeObserver(updateIndicator);
    observer.observe(containerRef.current);
    // A tab grows when the font loads, inside a box that keeps its size.
    for (const el of labelRefs.current.values()) observer.observe(el);
    return () => observer.disconnect();
  }, [updateIndicator]);

  return (
    <div
      ref={containerRef}
      role="radiogroup"
      aria-label={label}
      onScroll={underline ? updateIndicator : undefined}
      className={cn(
        "relative flex max-w-full overflow-x-auto",
        underline
          ? "border-b border-border"
          : cn("bg-muted/50 p-0.5", shapeClass),
        underline &&
          more &&
          "[mask-image:linear-gradient(to_right,black_calc(100%-24px),transparent)]",
      )}
    >
      {/* Sliding indicator; in dark, card would sit flat on the track, so it takes input */}
      {indicator && (
        <div
          aria-hidden
          className={cn(
            "absolute transition-[transform,width] duration-200 ease-out motion-reduce:transition-none",
            underline
              ? "bottom-0 h-0.5 bg-primary"
              : cn(
                  "top-0.5 bottom-0.5 bg-card shadow-sm dark:bg-input",
                  shapeClass,
                ),
          )}
          style={{
            transform: `translateX(${indicator.left}px)`,
            width: indicator.width,
            left: 0,
          }}
        />
      )}

      {/* Options — native radio inputs for accessibility + keyboard nav */}
      {options.map((option) => {
        const isActive = option.value === value;
        return (
          <label
            key={option.value}
            ref={(el) => {
              if (el) labelRefs.current.set(option.value, el);
            }}
            className={cn(
              "relative z-10 inline-flex cursor-pointer select-none items-center justify-center gap-1.5 whitespace-nowrap px-3 text-center font-medium transition-colors duration-150 has-focus-visible:outline-none has-focus-visible:ring-2 has-focus-visible:ring-ring",
              underline ? "shrink-0 has-focus-visible:ring-inset" : "flex-1",
              shapeClass,
              sizeClass,
              isActive
                ? "text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            <input
              type="radio"
              name={groupName}
              value={option.value}
              aria-label={
                option.count === undefined
                  ? undefined
                  : `${option.label} ${option.count}`
              }
              checked={isActive}
              onChange={() => onChange(option.value)}
              className="sr-only"
            />
            {option.icon}
            {option.label}
            {option.count !== undefined && (
              <span
                className={cn(
                  "text-xs font-medium tabular-nums text-muted-foreground",
                  isActive && "dark:text-secondary-foreground",
                )}
              >
                {option.count}
              </span>
            )}
          </label>
        );
      })}
    </div>
  );
}

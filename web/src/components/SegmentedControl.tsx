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
  options: Array<{ value: T; label: string; icon?: ReactNode }>;
  value: T;
  onChange: (value: T) => void;
  size?: "sm" | "default";
  shape?: "rounded" | "pill";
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
  onChange,
  size = "default",
  shape = "rounded",
}: SegmentedControlProps<T>) {
  const groupName = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const labelRefs = useRef<Map<T, HTMLLabelElement>>(new Map());
  const [indicator, setIndicator] = useState<{
    left: number;
    width: number;
  } | null>(null);

  const shapeClass = shapeClasses[shape];
  const sizeClass = sizeClasses[size];

  // Measure and position the sliding indicator
  const updateIndicator = useCallback(() => {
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
    return () => observer.disconnect();
  }, [updateIndicator]);

  return (
    <div
      ref={containerRef}
      role="radiogroup"
      className={cn(
        "relative flex max-w-full overflow-x-auto bg-muted/50 p-0.5",
        shapeClass,
      )}
    >
      {/* Sliding indicator */}
      {indicator && (
        <div
          aria-hidden
          className={cn(
            "absolute top-0.5 bottom-0.5 bg-card shadow-sm transition-[transform,width] duration-200 ease-out",
            shapeClass,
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
              "relative z-10 inline-flex flex-1 cursor-pointer select-none items-center justify-center gap-1.5 whitespace-nowrap px-3 text-center font-medium transition-colors duration-150 has-focus-visible:outline-none has-focus-visible:ring-2 has-focus-visible:ring-ring",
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
              checked={isActive}
              onChange={() => onChange(option.value)}
              className="sr-only"
            />
            {option.icon}
            {option.label}
          </label>
        );
      })}
    </div>
  );
}

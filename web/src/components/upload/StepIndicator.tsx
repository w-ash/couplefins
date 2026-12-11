import { Check } from "lucide-react";
import { cn } from "@/lib/cn";

const STEPS = ["Select file", "Preview", "Done"] as const;

/** The upload's three steps as dots on a line; steps before the current one are done. */
export function StepIndicator({ current }: { current: number }) {
  return (
    <nav aria-label="Upload progress" className="mb-8">
      <ol className="flex items-center">
        {STEPS.map((label, i) => {
          const done = i < current;
          const isCurrent = i === current;
          return (
            <li
              key={label}
              aria-current={isCurrent ? "step" : undefined}
              className="flex flex-1 items-center last:flex-none"
            >
              <div className="flex flex-col items-center gap-1.5">
                <div
                  className={cn(
                    "flex items-center justify-center rounded-full transition-all duration-500",
                    done
                      ? "size-4 bg-primary"
                      : isCurrent
                        ? "size-2 bg-primary ring-[3px] ring-primary/20"
                        : "size-1.5 bg-border",
                  )}
                >
                  {done && (
                    <Check
                      className="size-2.5 text-primary-foreground"
                      strokeWidth={3}
                      aria-hidden
                    />
                  )}
                </div>
                <span
                  className={cn(
                    "sr-only text-xs sm:not-sr-only",
                    isCurrent
                      ? "font-medium text-foreground"
                      : done
                        ? "text-primary"
                        : "text-muted-foreground",
                  )}
                >
                  {label}
                  {done && <span className="sr-only"> (done)</span>}
                </span>
              </div>
              {i < STEPS.length - 1 && (
                <div className="mx-2 h-0.5 flex-1 rounded-full bg-border">
                  <div
                    className="h-full rounded-full bg-primary transition-all duration-500 ease-out"
                    style={{ width: done ? "100%" : "0%" }}
                  />
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

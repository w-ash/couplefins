import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { cn } from "@/lib/cn";
import { inputSurfaceClass } from "@/lib/input-styles";

interface TransactionSearchProps {
  value: string;
  onChange: (value: string) => void;
  filteredCount: number;
  totalCount: number;
}

export function TransactionSearch({
  value,
  onChange,
  filteredCount,
  totalCount,
}: TransactionSearchProps) {
  const [local, setLocal] = useState(value);

  // Sync external value changes (e.g. clearAll)
  useEffect(() => {
    setLocal(value);
  }, [value]);

  // Debounce local → parent
  useEffect(() => {
    if (local === value) return;
    const timer = setTimeout(() => onChange(local), 150);
    return () => clearTimeout(timer);
  }, [local, value, onChange]);

  const showCount = filteredCount !== totalCount;

  return (
    <div className="flex items-center gap-3">
      <div className="relative flex-1">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <input
          type="text"
          value={local}
          onChange={(e) => setLocal(e.target.value)}
          placeholder="Search transactions..."
          className={cn(inputSurfaceClass, "w-full py-2 pl-9 pr-9")}
        />
        {local && (
          <button
            type="button"
            onClick={() => {
              setLocal("");
              onChange("");
            }}
            aria-label="Clear search"
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="size-4" aria-hidden />
          </button>
        )}
      </div>
      {showCount && (
        <p className="shrink-0 text-sm text-muted-foreground">
          Showing {filteredCount} of {totalCount}
        </p>
      )}
    </div>
  );
}

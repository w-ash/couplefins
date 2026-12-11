import { type RadioCardOption, RadioCards } from "@/components/RadioCards";
import { cn } from "@/lib/cn";
import { formatFullDate, localISODate } from "@/lib/format";
import { baseInputClass } from "@/lib/input-styles";

/** When a token expires: a preset length, a date, or the same length as the token it replaces. */
export interface Expiry {
  choice: "same" | "7d" | "30d" | "90d" | "365d" | "date";
  date: string;
}

const DAY_MS = 86_400_000;

const PRESETS: { value: Expiry["choice"]; label: string; days: number }[] = [
  { value: "7d", label: "7 days", days: 7 },
  { value: "30d", label: "30 days", days: 30 },
  { value: "90d", label: "90 days", days: 90 },
  { value: "365d", label: "1 year", days: 365 },
];

function daysFromNow(days: number): Date {
  return new Date(Date.now() + days * DAY_MS);
}

/** The request's `expires` field: a preset, a date, or null for the same length as before. */
export function expiresField({ choice, date }: Expiry): string | null {
  if (choice === "same") return null;
  return choice === "date" ? date : choice;
}

export function expiryReady({ choice, date }: Expiry): boolean {
  return choice !== "date" || date !== "";
}

export function ExpiryPicker({
  value,
  onChange,
  allowSame,
}: {
  value: Expiry;
  onChange: (value: Expiry) => void;
  allowSame: boolean;
}) {
  const options: RadioCardOption<Expiry["choice"]>[] = [
    ...(allowSame
      ? [{ value: "same" as const, label: "Same length as before" }]
      : []),
    ...PRESETS.map((p) => ({
      value: p.value,
      label: p.label,
      detail: formatFullDate(daysFromNow(p.days).toISOString()),
      description:
        p.value === "365d" ? "Long-lived, for unattended jobs" : undefined,
    })),
    { value: "date", label: "On a date" },
  ];
  return (
    <div className="space-y-2">
      <RadioCards
        legend="Expires"
        options={options}
        value={value.choice}
        onChange={(choice) => onChange({ ...value, choice })}
      />
      {value.choice === "date" && (
        <input
          type="date"
          aria-label="Expiry date"
          value={value.date}
          min={localISODate(daysFromNow(1))}
          max={localISODate(daysFromNow(365))}
          onChange={(e) => onChange({ ...value, date: e.target.value })}
          className={cn("w-full", baseInputClass)}
        />
      )}
    </div>
  );
}

/** A role's scopes: fixed by the role, so shown, not chosen. */
export function ScopeList({ scopes }: { scopes: string[] }) {
  return (
    <div className="space-y-1.5">
      <p className="text-sm font-medium text-foreground">What it may do</p>
      <ul className="flex flex-wrap gap-2" aria-label="Scopes">
        {scopes.map((scope) => (
          <li
            key={scope}
            className="rounded-lg border border-border-muted px-3 py-1.5 font-mono text-xs text-foreground"
          >
            {scope}
          </li>
        ))}
      </ul>
    </div>
  );
}

import { KeyRound } from "lucide-react";
import { Link } from "react-router";
import { useGetTokenWarnings } from "@/api/generated/tokens/tokens";
import { WarningBanner } from "@/components/WarningBanner";
import { cn } from "@/lib/cn";
import { formatFullDate } from "@/lib/format";
import { actionLinkClass } from "@/lib/input-styles";

/** Names each token within 14 days of expiry, with a link to rotate it. */
export function TokenExpiryBanner() {
  const { data } = useGetTokenWarnings();
  const tokens = data?.status === 200 ? data.data : [];
  if (tokens.length === 0) return null;
  return (
    <div className="mx-auto max-w-4xl px-4 pt-4 md:px-6">
      <WarningBanner
        role="status"
        icon={KeyRound}
        title={
          tokens.length === 1
            ? "A token expires soon"
            : `${tokens.length} tokens expire soon`
        }
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <ul className="space-y-0.5 text-sm text-warning-muted-foreground">
            {tokens.map((t) => (
              <li key={t.id}>
                <span className="font-mono">{t.name}</span> expires{" "}
                <span className="tabular-nums">
                  {formatFullDate(t.expires_at)}
                </span>
              </li>
            ))}
          </ul>
          <Link
            to="/settings#settings-tokens"
            className={cn(
              actionLinkClass,
              "shrink-0 justify-center px-3 py-1.5",
            )}
          >
            Rotate
          </Link>
        </div>
      </WarningBanner>
    </div>
  );
}

import {
  Ban,
  CircleCheck,
  Clock,
  type LucideIcon,
  RefreshCw,
  Repeat,
} from "lucide-react";
import type { ReactNode } from "react";
import type { TokenResponse, TokenState } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Pill } from "@/components/Pill";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { formatDateTime, formatFullDate, plural } from "@/lib/format";
import type { Tone } from "@/lib/tone";

const STATES: Record<
  TokenState,
  { label: string; icon: LucideIcon; tone: Tone }
> = {
  live: { label: "Live", icon: CircleCheck, tone: "primary" },
  overlap: { label: "Overlap", icon: Repeat, tone: "warning" },
  expired: { label: "Expired", icon: Clock, tone: "destructive" },
  revoked: { label: "Revoked", icon: Ban, tone: "muted" },
  superseded: { label: "Superseded", icon: RefreshCw, tone: "muted" },
};

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm text-foreground">{children}</dd>
    </div>
  );
}

function Line({ mono, children }: { mono?: boolean; children: ReactNode }) {
  return (
    <span
      className={cn(
        "block text-xs text-muted-foreground",
        mono && "break-all font-mono",
      )}
    >
      {children}
    </span>
  );
}

export function TokenRow({
  token,
  personName,
  onRotate,
  onRevoke,
  onEndOverlap,
  endingOverlap,
}: {
  token: TokenResponse;
  personName: (id: string) => string;
  onRotate: () => void;
  onRevoke: () => void;
  onEndOverlap: () => void;
  endingOverlap: boolean;
}) {
  const { state } = token;
  const working = state === "live" || state === "overlap";
  const canRotate = state === "live" || state === "expired";
  const by = (id: string | null) => `by ${id ? personName(id) : "CLI"}`;
  return (
    <li
      aria-label={token.name}
      className={cn(
        "rounded-lg border border-border-muted px-4 py-3",
        !working && "bg-muted/30",
      )}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span
          className={cn(
            "font-mono text-sm font-medium",
            working ? "text-foreground" : "text-muted-foreground",
          )}
        >
          {token.name}
        </span>
        <ToneBadge tone={STATES[state].tone} icon={STATES[state].icon}>
          {STATES[state].label}
        </ToneBadge>
        {token.long_lived && <Pill>Long-lived</Pill>}
        <span className="ml-auto font-mono text-xs text-muted-foreground">
          …{token.last_four}
        </span>
      </div>

      <p className="mt-1 text-xs text-muted-foreground">
        <span className="font-mono">{token.role}</span>
        {token.for_person_id && <> · for {personName(token.for_person_id)}</>}
        {" · "}
        <span className="font-mono">{token.scopes.join(", ")}</span>
      </p>

      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3">
        <Detail label="Created">
          {formatFullDate(token.created_at)}
          <Line>{by(token.created_by_person_id)}</Line>
        </Detail>
        <Detail label="Expiry">
          <span className="tabular-nums">
            {formatFullDate(token.expires_at)}
          </span>
        </Detail>
        <Detail label="Last used">
          {token.last_used_at ? (
            <>
              {formatDateTime(token.last_used_at)}
              {token.last_used_route && (
                <Line mono>{token.last_used_route}</Line>
              )}
            </>
          ) : (
            <span className="text-muted-foreground">Never</span>
          )}
        </Detail>
        {state === "overlap" && token.overlap_ends_at && (
          <Detail label="Old token works until">
            {formatDateTime(token.overlap_ends_at)}
          </Detail>
        )}
        {token.revoked_at && (
          <Detail label="Revoked on">
            {formatFullDate(token.revoked_at)}
            <Line>{by(token.revoked_by_person_id)}</Line>
          </Detail>
        )}
        {token.failed_uses > 0 && (
          <Detail label="Failed uses">
            <span className="text-negative tabular-nums">
              {plural("time", token.failed_uses)}
            </span>
            {token.last_failed_at && (
              <Line>
                Last {formatDateTime(token.last_failed_at)}
                {token.last_failed_reason && `, ${token.last_failed_reason}`}
              </Line>
            )}
          </Detail>
        )}
        {token.note && <Detail label="Kept in">{token.note}</Detail>}
      </dl>

      {(canRotate || working) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {canRotate && (
            <Button
              variant="secondary"
              size="sm"
              onClick={onRotate}
              icon={<RefreshCw className="size-3.5" />}
            >
              Rotate
            </Button>
          )}
          {state === "overlap" && (
            <Button
              variant="secondary"
              size="sm"
              onClick={onEndOverlap}
              loading={endingOverlap}
              loadingText="Ending"
            >
              End Overlap
            </Button>
          )}
          {working && (
            <Button
              variant="quiet"
              tone="destructive"
              onClick={onRevoke}
              icon={<Ban className="size-3.5" />}
            >
              Revoke
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

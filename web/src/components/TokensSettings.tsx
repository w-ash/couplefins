import { useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Check,
  CircleCheck,
  Clock,
  Copy,
  KeyRound,
  type LucideIcon,
  Plus,
  RefreshCw,
  Repeat,
} from "lucide-react";
import { type ReactNode, useId, useState } from "react";
import { errorMessage } from "@/api/client";
import type {
  IssuedTokenResponse,
  PersonResponse,
  RoleResponse,
  TokenResponse,
  TokenState,
} from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import {
  useCreateToken,
  useEndTokenOverlap,
  useGetTokenRoles,
  useGetTokens,
  useRevokeToken,
  useRotateToken,
} from "@/api/generated/tokens/tokens";
import { BottomSheet } from "@/components/BottomSheet";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { ExpandChevron } from "@/components/ExpandChevron";
import { InlineError } from "@/components/InlineError";
import { PageError, PageLoading } from "@/components/PageStates";
import { Pill } from "@/components/Pill";
import { WarningBanner } from "@/components/WarningBanner";
import { useCopyFeedback } from "@/hooks/useCopyFeedback";
import { useIsMobile } from "@/hooks/useIsMobile";
import { TOKEN_QUERY_KEYS } from "@/hooks/useRealtimeSync";
import { cn } from "@/lib/cn";
import {
  formatDateTime,
  formatFullDate,
  localISODate,
  plural,
} from "@/lib/format";
import {
  baseInputClass,
  fieldLabelClass,
  selectInputClass,
} from "@/lib/input-styles";
import { usePersonMaps } from "@/lib/persons";

// -- State display --

const STATE_DISPLAY: Record<
  TokenState,
  { label: string; icon: LucideIcon; className: string }
> = {
  live: { label: "Live", icon: CircleCheck, className: "text-positive" },
  overlap: { label: "Overlap", icon: Repeat, className: "text-warning" },
  expired: { label: "Expired", icon: Clock, className: "text-negative" },
  revoked: { label: "Revoked", icon: Ban, className: "text-muted-foreground" },
  superseded: {
    label: "Superseded",
    icon: RefreshCw,
    className: "text-muted-foreground",
  },
};

function StateBadge({ state }: { state: TokenState }) {
  const { label, icon: Icon, className } = STATE_DISPLAY[state];
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 text-xs font-medium",
        className,
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {label}
    </span>
  );
}

/** Tokens that can never work again, listed apart from the rest. */
const ENDED_STATES: ReadonlySet<TokenState> = new Set([
  "revoked",
  "superseded",
]);

// -- Expiry choice --

type ExpiryValue = "same" | "7d" | "30d" | "90d" | "365d" | "date";

const DAY_MS = 86_400_000;

const EXPIRY_OPTIONS: Array<{
  value: Exclude<ExpiryValue, "same" | "date">;
  label: string;
  days: number;
  hint?: string;
}> = [
  { value: "7d", label: "7 days", days: 7 },
  { value: "30d", label: "30 days", days: 30 },
  { value: "90d", label: "90 days", days: 90 },
  {
    value: "365d",
    label: "1 year",
    days: 365,
    hint: "Long-lived, for unattended jobs",
  },
];

function daysFromNow(days: number): string {
  return new Date(Date.now() + days * DAY_MS).toISOString();
}

/** The request's `expires` field: a choice, a date, or null for the server's default. */
function expiresField(value: ExpiryValue, date: string): string | null {
  if (value === "same") return null;
  if (value === "date") return date;
  return value;
}

function ExpiryPicker({
  value,
  onChange,
  date,
  onDateChange,
  allowSame,
}: {
  value: ExpiryValue;
  onChange: (value: ExpiryValue) => void;
  date: string;
  onDateChange: (date: string) => void;
  allowSame: boolean;
}) {
  const name = useId();
  const today = new Date();
  const min = localISODate(new Date(today.getTime() + DAY_MS));
  const max = localISODate(new Date(today.getTime() + 365 * DAY_MS));
  const options: Array<{
    value: ExpiryValue;
    label: string;
    detail?: string;
    hint?: string;
  }> = [
    ...(allowSame
      ? [{ value: "same" as const, label: "Same length as before" }]
      : []),
    ...EXPIRY_OPTIONS.map((o) => ({
      value: o.value,
      label: o.label,
      detail: formatFullDate(daysFromNow(o.days)),
      hint: o.hint,
    })),
    { value: "date", label: "On a date" },
  ];
  return (
    <fieldset className="space-y-1.5">
      <legend className="mb-1.5 text-sm font-medium text-foreground">
        Expires
      </legend>
      {options.map((o) => (
        <label
          key={o.value}
          className={cn(
            "flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2.5 text-sm transition-colors duration-150 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring",
            value === o.value
              ? "border-primary bg-primary-muted/40"
              : "border-border-muted hover:bg-muted/50",
          )}
        >
          <input
            type="radio"
            name={name}
            value={o.value}
            checked={value === o.value}
            onChange={() => onChange(o.value)}
            className="mt-0.5 accent-primary"
          />
          <span className="min-w-0 flex-1">
            <span className="flex flex-wrap items-baseline justify-between gap-x-2">
              <span className="font-medium text-foreground">{o.label}</span>
              {o.detail && (
                <span className="text-xs tabular-nums text-muted-foreground">
                  {o.detail}
                </span>
              )}
            </span>
            {o.hint && (
              <span className="block text-xs text-muted-foreground">
                {o.hint}
              </span>
            )}
          </span>
        </label>
      ))}
      {value === "date" && (
        <input
          type="date"
          aria-label="Expiry date"
          value={date}
          min={min}
          max={max}
          onChange={(e) => onDateChange(e.target.value)}
          className={cn("w-full", baseInputClass)}
        />
      )}
    </fieldset>
  );
}

// -- Scope choice --

function ScopePicker({
  allowed,
  selected,
  onChange,
}: {
  allowed: string[];
  selected: string[];
  onChange: (scopes: string[]) => void;
}) {
  function toggle(scope: string) {
    onChange(
      selected.includes(scope)
        ? selected.filter((s) => s !== scope)
        : [...selected, scope],
    );
  }
  return (
    <fieldset className="space-y-1.5">
      <legend className="mb-1.5 text-sm font-medium text-foreground">
        What it may do
      </legend>
      <div className="flex flex-wrap gap-2">
        {allowed.map((scope) => (
          <label
            key={scope}
            className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-border-muted px-3 py-2 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring sm:min-h-0"
          >
            <input
              type="checkbox"
              checked={selected.includes(scope)}
              onChange={() => toggle(scope)}
              className="accent-primary"
            />
            <span className="font-mono text-xs text-foreground">{scope}</span>
          </label>
        ))}
      </div>
      {selected.length === 0 && (
        <p className="text-xs text-muted-foreground">Pick at least one.</p>
      )}
    </fieldset>
  );
}

// -- Dialog shell: a Dialog on desktop, a BottomSheet at phone width --

function TokenDialog({
  open,
  onClose,
  title,
  size = "default",
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  size?: "sm" | "default";
  children: ReactNode;
}) {
  const isMobile = useIsMobile();
  const titleId = useId();
  const body = open && (
    <>
      <h3 id={titleId} className="text-lg font-medium text-foreground">
        {title}
      </h3>
      <div className="mt-4">{children}</div>
    </>
  );
  if (isMobile) {
    return (
      <BottomSheet open={open} onClose={onClose}>
        <div className="max-h-[85dvh] overflow-y-auto pb-5">{body}</div>
      </BottomSheet>
    );
  }
  return (
    <Dialog open={open} onClose={onClose} size={size} aria-labelledby={titleId}>
      {body}
    </Dialog>
  );
}

function DialogActions({ children }: { children: ReactNode }) {
  return (
    <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end sm:gap-3">
      {children}
    </div>
  );
}

// -- The secret, shown once --

function SecretView({
  issued,
  onDone,
}: {
  issued: IssuedTokenResponse;
  onDone: () => void;
}) {
  const { copied, markCopied } = useCopyFeedback();
  async function copy() {
    await navigator.clipboard.writeText(issued.secret);
    markCopied();
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Copy the token for{" "}
        <span className="font-medium text-foreground">{issued.token.name}</span>{" "}
        and store it
        {issued.token.note ? (
          <>
            {" "}
            in <span className="text-foreground">{issued.token.note}</span>
          </>
        ) : (
          " where its job will read it"
        )}
        .
      </p>
      <div className="rounded-lg border border-border bg-muted/40 p-3">
        <code
          data-testid="token-secret"
          className="block select-all break-all font-mono text-sm text-foreground"
        >
          {issued.secret}
        </code>
      </div>
      <Button
        variant="secondary"
        size="sm"
        onClick={copy}
        icon={
          copied ? <Check className="size-4" /> : <Copy className="size-4" />
        }
      >
        {copied ? "Copied" : "Copy Token"}
      </Button>
      <WarningBanner role="status" title="This token cannot be shown again">
        <p className="text-xs text-warning-muted-foreground">
          If it is lost, rotate it to get a new one.
        </p>
      </WarningBanner>
      <DialogActions>
        <Button onClick={onDone}>Done</Button>
      </DialogActions>
    </div>
  );
}

// -- Create --

/** A role's spec: `agent:<name>` roles share the `agent` spec. */
function roleSpecFor(
  roles: RoleResponse[],
  role: string,
): RoleResponse | undefined {
  return roles.find((r) => r.name === role.split(":")[0]);
}

function CreateTokenForm({
  roles,
  persons,
  onIssued,
  onCancel,
}: {
  roles: RoleResponse[];
  persons: PersonResponse[];
  onIssued: (issued: IssuedTokenResponse) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [roleName, setRoleName] = useState(roles[0]?.name ?? "");
  const role = roles.find((r) => r.name === roleName);
  const [scopes, setScopes] = useState<string[]>(role?.preselected ?? []);
  const [personId, setPersonId] = useState("");
  const [agentName, setAgentName] = useState("");
  const [expiry, setExpiry] = useState<ExpiryValue>("90d");
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");
  const nameId = useId();
  const agentNameId = useId();
  const roleId = useId();
  const personFieldId = useId();
  const noteId = useId();

  const mutation = useCreateToken({
    mutation: {
      onSuccess: (res) => {
        if (res.status === 201) onIssued(res.data);
      },
    },
  });

  function chooseRole(next: string) {
    setRoleName(next);
    setScopes(roles.find((r) => r.name === next)?.preselected ?? []);
    setPersonId("");
  }

  const ready =
    name.trim() !== "" &&
    role !== undefined &&
    scopes.length > 0 &&
    (!role.for_person || personId !== "") &&
    (!role.named || /^[a-z0-9][a-z0-9._-]{0,63}$/.test(agentName.trim())) &&
    (expiry !== "date" || date !== "");

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready) return;
    mutation.mutate({
      data: {
        name: name.trim(),
        role: role.named ? `${role.name}:${agentName.trim()}` : role.name,
        scopes,
        expires: expiresField(expiry, date),
        note: note.trim(),
        for_person_id: role.for_person ? personId : null,
      },
    });
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="space-y-1">
        <label htmlFor={nameId} className={fieldLabelClass}>
          Name
        </label>
        <input
          id={nameId}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. nightly-sync"
          autoComplete="off"
          className={cn("w-full font-mono", baseInputClass)}
        />
        <p className="text-xs text-muted-foreground">
          Lowercase letters, digits, dots, and dashes.
        </p>
      </div>

      <div className="space-y-1">
        <label htmlFor={roleId} className={fieldLabelClass}>
          Role
        </label>
        <select
          id={roleId}
          value={roleName}
          onChange={(e) => chooseRole(e.target.value)}
          className={cn("w-full", selectInputClass)}
        >
          {roles.map((r) => (
            <option key={r.name} value={r.name}>
              {r.name}
            </option>
          ))}
        </select>
        {role?.description && (
          <p className="text-xs text-muted-foreground">{role.description}</p>
        )}
      </div>

      {role?.named && (
        <div className="space-y-1">
          <label htmlFor={agentNameId} className={fieldLabelClass}>
            Agent name
          </label>
          <input
            id={agentNameId}
            value={agentName}
            onChange={(e) => setAgentName(e.target.value)}
            placeholder="e.g. checker"
            autoComplete="off"
            className={cn("w-full font-mono", baseInputClass)}
          />
          <p className="text-xs text-muted-foreground">
            The role becomes {role.name}:{agentName.trim() || "name"}. It starts
            read-only; tick tracker:write to let it write.
          </p>
        </div>
      )}

      {role?.for_person && (
        <div className="space-y-1">
          <label htmlFor={personFieldId} className={fieldLabelClass}>
            Acts for
          </label>
          <select
            id={personFieldId}
            value={personId}
            onChange={(e) => setPersonId(e.target.value)}
            className={cn("w-full", selectInputClass)}
          >
            <option value="">Choose a person</option>
            {persons.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
      )}

      {role && (
        <ScopePicker
          allowed={role.allowed}
          selected={scopes}
          onChange={setScopes}
        />
      )}

      <ExpiryPicker
        value={expiry}
        onChange={setExpiry}
        date={date}
        onDateChange={setDate}
        allowSame={false}
      />

      <div className="space-y-1">
        <label htmlFor={noteId} className={fieldLabelClass}>
          Where will this token be kept?
        </label>
        <input
          id={noteId}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="e.g. the keychain on the home server"
          maxLength={500}
          className={cn("w-full", baseInputClass)}
        />
        <p className="text-xs text-muted-foreground">
          So whoever rotates it next knows where to put the new one.
        </p>
      </div>

      {mutation.isError && (
        <InlineError>
          {errorMessage(mutation.error, "Could not create the token")}
        </InlineError>
      )}

      <DialogActions>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={!ready}
          loading={mutation.isPending}
          loadingText="Creating"
        >
          Create Token
        </Button>
      </DialogActions>
    </form>
  );
}

// -- Rotate --

function RotateTokenForm({
  token,
  roles,
  onIssued,
  onCancel,
}: {
  token: TokenResponse;
  roles: RoleResponse[];
  onIssued: (issued: IssuedTokenResponse) => void;
  onCancel: () => void;
}) {
  const spec = roleSpecFor(roles, token.role);
  const [scopes, setScopes] = useState<string[]>(token.scopes);
  const [expiry, setExpiry] = useState<ExpiryValue>("same");
  const [date, setDate] = useState("");

  const mutation = useRotateToken({
    mutation: {
      onSuccess: (res) => {
        if (res.status === 201) onIssued(res.data);
      },
    },
  });

  const ready = scopes.length > 0 && (expiry !== "date" || date !== "");

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready) return;
    mutation.mutate({
      tokenId: token.id,
      data: {
        scopes: spec ? scopes : null,
        expires: expiresField(expiry, date),
      },
    });
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <p className="text-sm text-muted-foreground">
        A new token with the same name and role replaces this one. The old one
        keeps working for 7 days, so its job can switch over; you can end that
        sooner.
      </p>
      {spec ? (
        <ScopePicker
          allowed={spec.allowed}
          selected={scopes}
          onChange={setScopes}
        />
      ) : (
        <p className="font-mono text-xs text-muted-foreground">
          {token.scopes.join(", ")}
        </p>
      )}
      <ExpiryPicker
        value={expiry}
        onChange={setExpiry}
        date={date}
        onDateChange={setDate}
        allowSame
      />
      {mutation.isError && (
        <InlineError>
          {errorMessage(mutation.error, "Could not rotate the token")}
        </InlineError>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={!ready}
          loading={mutation.isPending}
          loadingText="Rotating"
        >
          Rotate Token
        </Button>
      </DialogActions>
    </form>
  );
}

// -- Revoke --

function RevokeConfirm({
  token,
  onDone,
  onCancel,
}: {
  token: TokenResponse;
  onDone: () => void;
  onCancel: () => void;
}) {
  const mutation = useRevokeToken({ mutation: { onSuccess: onDone } });
  return (
    <div>
      <p className="text-sm text-muted-foreground">
        Anything using{" "}
        <span className="font-mono text-foreground">{token.name}</span> is
        refused from its next request. This cannot be undone.
      </p>
      {mutation.isError && (
        <div className="mt-3">
          <InlineError>
            {errorMessage(mutation.error, "Could not revoke the token")}
          </InlineError>
        </div>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          variant="destructive"
          loading={mutation.isPending}
          loadingText="Revoking"
          onClick={() => mutation.mutate({ tokenId: token.id })}
        >
          Revoke Token
        </Button>
      </DialogActions>
    </div>
  );
}

// -- List --

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm text-foreground">{children}</dd>
    </div>
  );
}

/** Who did it: a person's name, or "CLI" when no person did. */
function ByLine({
  personId,
  personName,
}: {
  personId: string | null;
  personName: (id: string) => string;
}) {
  return (
    <span className="block text-xs text-muted-foreground">
      by {personId ? personName(personId) : "CLI"}
    </span>
  );
}

function TokenRow({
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
  const ended = token.state !== "live" && token.state !== "overlap";
  const canRotate = token.state === "live" || token.state === "expired";
  const canRevoke = token.state === "live" || token.state === "overlap";
  return (
    <li
      aria-label={token.name}
      className={cn(
        "rounded-lg border border-border-muted px-4 py-3",
        ended && "bg-muted/30",
      )}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span
          className={cn(
            "font-mono text-sm font-medium",
            ended ? "text-muted-foreground" : "text-foreground",
          )}
        >
          {token.name}
        </span>
        <StateBadge state={token.state} />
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
          <ByLine
            personId={token.created_by_person_id}
            personName={personName}
          />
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
                <span className="block break-all font-mono text-xs text-muted-foreground">
                  {token.last_used_route}
                </span>
              )}
            </>
          ) : (
            <span className="text-muted-foreground">Never</span>
          )}
        </Detail>
        {token.state === "overlap" && token.overlap_ends_at && (
          <Detail label="Old token works until">
            {formatDateTime(token.overlap_ends_at)}
          </Detail>
        )}
        {token.revoked_at && (
          <Detail label="Revoked on">
            {formatFullDate(token.revoked_at)}
            <ByLine
              personId={token.revoked_by_person_id}
              personName={personName}
            />
          </Detail>
        )}
        {token.failed_uses > 0 && (
          <Detail label="Failed uses">
            <span className="text-negative tabular-nums">
              {plural("time", token.failed_uses)}
            </span>
            {token.last_failed_at && (
              <span className="block text-xs text-muted-foreground">
                Last {formatDateTime(token.last_failed_at)}
                {token.last_failed_reason && `, ${token.last_failed_reason}`}
              </span>
            )}
          </Detail>
        )}
        {token.note && <Detail label="Kept in">{token.note}</Detail>}
      </dl>

      {(canRotate || canRevoke) && (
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
          {token.state === "overlap" && (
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
          {canRevoke && (
            <Button
              variant="secondary"
              size="sm"
              onClick={onRevoke}
              icon={<Ban className="size-3.5" />}
              className="text-destructive"
            >
              Revoke
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

type Panel =
  | { kind: "create" }
  | { kind: "rotate"; token: TokenResponse }
  | { kind: "revoke"; token: TokenResponse }
  | { kind: "secret"; issued: IssuedTokenResponse };

function panelTitle(panel: Panel): string {
  switch (panel.kind) {
    case "create":
      return "Create a token";
    case "rotate":
      return `Rotate ${panel.token.name}`;
    case "revoke":
      return `Revoke ${panel.token.name}?`;
    case "secret":
      return "Copy your token now";
  }
}

/** Every service token, and the controls to create, rotate, and revoke one. */
export function TokensSettings() {
  const queryClient = useQueryClient();
  const tokensQuery = useGetTokens();
  const rolesQuery = useGetTokenRoles();
  const { data: personsResponse } = useGetPersons();
  const persons =
    personsResponse?.status === 200 ? personsResponse.data : undefined;
  const { getPersonName } = usePersonMaps(persons);
  const tokens = tokensQuery.data?.status === 200 ? tokensQuery.data.data : [];
  const roles = rolesQuery.data?.status === 200 ? rolesQuery.data.data : [];

  const [panel, setPanel] = useState<Panel | null>(null);
  const [endingId, setEndingId] = useState<string | null>(null);
  const [showEnded, setShowEnded] = useState(false);

  function invalidate() {
    for (const queryKey of TOKEN_QUERY_KEYS) {
      queryClient.invalidateQueries({ queryKey });
    }
  }

  function showSecret(issued: IssuedTokenResponse) {
    invalidate();
    setPanel({ kind: "secret", issued });
  }

  const close = () => setPanel(null);

  const endOverlap = useEndTokenOverlap({
    mutation: {
      onSettled: () => {
        setEndingId(null);
        invalidate();
      },
    },
  });

  const current = tokens.filter((t) => !ENDED_STATES.has(t.state));
  const ended = tokens.filter((t) => ENDED_STATES.has(t.state));

  function renderRow(t: TokenResponse) {
    return (
      <TokenRow
        key={t.id}
        token={t}
        personName={getPersonName}
        onRotate={() => setPanel({ kind: "rotate", token: t })}
        onRevoke={() => setPanel({ kind: "revoke", token: t })}
        onEndOverlap={() => {
          setEndingId(t.id);
          endOverlap.mutate({ tokenId: t.id });
        }}
        endingOverlap={endingId === t.id && endOverlap.isPending}
      />
    );
  }

  if (tokensQuery.isLoading) return <PageLoading label="Loading tokens..." />;
  if (tokensQuery.isError) {
    return (
      <PageError
        error={new Error("Failed to load tokens.")}
        onRetry={() => tokensQuery.refetch()}
      />
    );
  }

  return (
    <div className="space-y-4">
      {tokens.length === 0 ? (
        <div className="flex items-center gap-3 rounded-lg border border-dashed border-border px-4 py-4 text-sm text-muted-foreground">
          <KeyRound className="size-4 shrink-0" aria-hidden />
          No tokens yet. Create one for each job or agent that calls Couplefins.
        </div>
      ) : (
        <>
          {current.length > 0 ? (
            <ul className="space-y-2">{current.map(renderRow)}</ul>
          ) : (
            <p className="text-sm text-muted-foreground">
              No token works right now.
            </p>
          )}
          {ended.length > 0 && (
            <div>
              <button
                type="button"
                aria-expanded={showEnded}
                onClick={() => setShowEnded(!showEnded)}
                className="flex items-center gap-1.5 rounded-md py-1 text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <ExpandChevron expanded={showEnded} />
                Revoked and superseded ({ended.length})
              </button>
              {showEnded && (
                <ul className="mt-2 space-y-2">{ended.map(renderRow)}</ul>
              )}
            </div>
          )}
        </>
      )}

      {endOverlap.isError && (
        <InlineError>
          {errorMessage(endOverlap.error, "Could not end the overlap")}
        </InlineError>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button
          size="sm"
          onClick={() => setPanel({ kind: "create" })}
          disabled={roles.length === 0}
          icon={<Plus className="size-4" />}
        >
          Create Token
        </Button>
        {rolesQuery.isSuccess && roles.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No roles are set up yet, so no token can be created.
          </p>
        )}
      </div>

      <TokenDialog
        open={panel !== null}
        onClose={close}
        title={panel ? panelTitle(panel) : ""}
        size={panel?.kind === "revoke" ? "sm" : "default"}
      >
        {panel?.kind === "create" && (
          <CreateTokenForm
            roles={roles}
            persons={persons ?? []}
            onIssued={showSecret}
            onCancel={close}
          />
        )}
        {panel?.kind === "rotate" && (
          <RotateTokenForm
            token={panel.token}
            roles={roles}
            onIssued={showSecret}
            onCancel={close}
          />
        )}
        {panel?.kind === "revoke" && (
          <RevokeConfirm
            token={panel.token}
            onDone={() => {
              invalidate();
              close();
            }}
            onCancel={close}
          />
        )}
        {panel?.kind === "secret" && (
          <SecretView issued={panel.issued} onDone={close} />
        )}
      </TokenDialog>
    </div>
  );
}

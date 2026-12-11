import { Plus } from "lucide-react";
import { useState } from "react";
import type {
  IssuedTokenResponse,
  TokenResponse,
  TokenState,
} from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import {
  useEndTokenOverlap,
  useGetTokenRoles,
  useGetTokens,
  useRevokeToken,
} from "@/api/generated/tokens/tokens";
import { Button } from "@/components/Button";
import { ConfirmDialog, Dialog } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
import { FormError } from "@/components/form";
import { Loaded } from "@/components/Page";
import { SectionEmpty } from "@/components/Section";
import { usePersonMaps } from "@/lib/persons";
import { useInvalidate, useSaved } from "@/lib/query-keys";
import { CreateTokenForm, RotateTokenForm, SecretView } from "./TokenForms";
import { TokenRow } from "./TokenRow";

/** Tokens that can never work again, listed apart from the rest. */
const ENDED_STATES: ReadonlySet<TokenState> = new Set([
  "revoked",
  "superseded",
]);

type Panel =
  | { kind: "create" }
  | { kind: "rotate"; token: TokenResponse }
  | { kind: "revoke"; token: TokenResponse }
  | { kind: "secret"; issued: IssuedTokenResponse };

type FormPanel = Exclude<Panel, { kind: "revoke" }>;

function panelTitle(panel: FormPanel): string {
  switch (panel.kind) {
    case "create":
      return "Create a token";
    case "rotate":
      return `Rotate ${panel.token.name}`;
    case "secret":
      return "Copy your token now";
  }
}

/** Every service token, and the controls to create, rotate, and revoke one. */
export function TokensSettings() {
  const invalidate = useInvalidate("tokens");
  const tokensQuery = useGetTokens();
  const rolesQuery = useGetTokenRoles();
  const { data: persons } = useGetPersons();
  const { getPersonName } = usePersonMaps(persons);
  const tokens = tokensQuery.data ?? [];
  const roles = rolesQuery.data ?? [];

  const [panel, setPanel] = useState<Panel | null>(null);
  const [showEnded, setShowEnded] = useState(false);

  function showSecret(issued: IssuedTokenResponse) {
    invalidate();
    setPanel({ kind: "secret", issued });
  }

  const close = () => setPanel(null);
  const revoking = panel?.kind === "revoke" ? panel.token : null;
  const formPanel = panel?.kind === "revoke" ? null : panel;
  const revoke = useRevokeToken(useSaved("tokens", close));

  const endOverlap = useEndTokenOverlap(useSaved("tokens"));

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
        onEndOverlap={() => endOverlap.mutate({ tokenId: t.id })}
        endingOverlap={
          endOverlap.isPending && endOverlap.variables?.tokenId === t.id
        }
      />
    );
  }

  return (
    <Loaded
      query={tokensQuery}
      label="Loading tokens..."
      errorFallback="Failed to load tokens."
    >
      {() => (
        <div className="space-y-4">
          {tokens.length === 0 ? (
            <SectionEmpty>
              No tokens yet. Create one for each job or agent that calls
              Couplefins.
            </SectionEmpty>
          ) : (
            <>
              {current.length > 0 ? (
                <ul className="space-y-2">{current.map(renderRow)}</ul>
              ) : (
                <SectionEmpty>No token works right now.</SectionEmpty>
              )}
              {ended.length > 0 && (
                <div>
                  <DisclosureButton
                    expanded={showEnded}
                    onToggle={() => setShowEnded(!showEnded)}
                  >
                    Revoked and superseded ({ended.length})
                  </DisclosureButton>
                  {showEnded && (
                    <ul className="mt-2 space-y-2">{ended.map(renderRow)}</ul>
                  )}
                </div>
              )}
            </>
          )}

          <FormError
            error={endOverlap.error}
            fallback="Could not end the overlap"
          />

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

          <Dialog
            open={formPanel !== null}
            onClose={close}
            title={formPanel ? panelTitle(formPanel) : ""}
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
            {panel?.kind === "secret" && (
              <SecretView issued={panel.issued} onDone={close} />
            )}
          </Dialog>
          <ConfirmDialog
            open={revoking !== null}
            onClose={close}
            title={`Revoke ${revoking?.name}?`}
            confirmLabel="Revoke Token"
            tone="destructive"
            mutation={revoke}
            errorFallback="Could not revoke the token"
            onConfirm={() =>
              revoking && revoke.mutate({ tokenId: revoking.id })
            }
          >
            Anything using{" "}
            <span className="font-mono text-foreground">{revoking?.name}</span>{" "}
            is refused from its next request. This cannot be undone.
          </ConfirmDialog>
        </div>
      )}
    </Loaded>
  );
}

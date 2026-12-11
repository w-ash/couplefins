import { useState } from "react";
import type {
  IssuedTokenResponse,
  PersonResponse,
  RoleResponse,
  TokenResponse,
} from "@/api/generated/model";
import { useCreateToken, useRotateToken } from "@/api/generated/tokens/tokens";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { CopyButton } from "@/components/CopyButton";
import { DialogActions, DialogForm } from "@/components/Dialog";
import { NamedOptions, Select, TextField } from "@/components/form";
import {
  type Expiry,
  ExpiryPicker,
  expiresField,
  expiryReady,
  ScopePicker,
} from "./TokenPickers";

/** The secret of a new token, shown once. */
export function SecretView({
  issued,
  onDone,
}: {
  issued: IssuedTokenResponse;
  onDone: () => void;
}) {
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
      <CopyButton
        label="Copy Token"
        onCopy={() => navigator.clipboard.writeText(issued.secret)}
      />
      <Banner
        tone="warning"
        role="status"
        title="This token cannot be shown again"
      >
        <p>If it is lost, rotate it to get a new one.</p>
      </Banner>
      <DialogActions>
        <Button onClick={onDone}>Done</Button>
      </DialogActions>
    </div>
  );
}

const AGENT_NAME = /^[a-z0-9][a-z0-9._-]{0,63}$/;

export function CreateTokenForm({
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
  const [role, setRole] = useState(roles[0]);
  const [scopes, setScopes] = useState(role.preselected);
  const [personId, setPersonId] = useState("");
  const [agentName, setAgentName] = useState("");
  const [expiry, setExpiry] = useState<Expiry>({ choice: "90d", date: "" });
  const [note, setNote] = useState("");
  const mutation = useCreateToken({ mutation: { onSuccess: onIssued } });

  function chooseRole(next: string) {
    const spec = roles.find((r) => r.name === next) ?? role;
    setRole(spec);
    setScopes(spec.preselected);
    setPersonId("");
  }

  const ready =
    name.trim() !== "" &&
    scopes.length > 0 &&
    (!role.for_person || personId !== "") &&
    (!role.named || AGENT_NAME.test(agentName.trim())) &&
    expiryReady(expiry);

  return (
    <DialogForm
      onSubmit={() =>
        mutation.mutate({
          data: {
            name: name.trim(),
            role: role.named ? `${role.name}:${agentName.trim()}` : role.name,
            scopes,
            expires: expiresField(expiry),
            note: note.trim(),
            for_person_id: role.for_person ? personId : null,
          },
        })
      }
      canSave={ready}
      mutation={mutation}
      errorFallback="Could not create the token"
      submitLabel="Create Token"
      onCancel={onCancel}
    >
      <TextField
        label="Name"
        hint="Lowercase letters, digits, dots, and dashes."
        value={name}
        onChange={setName}
        placeholder="e.g. nightly-sync"
        autoComplete="off"
        className="font-mono"
      />
      <Select
        label="Role"
        hint={role.description}
        value={role.name}
        onChange={chooseRole}
      >
        {roles.map((r) => (
          <option key={r.name} value={r.name}>
            {r.name}
          </option>
        ))}
      </Select>
      {role.named && (
        <TextField
          label="Agent name"
          hint={`The role becomes ${role.name}:${agentName.trim() || "name"}. It starts read-only; tick tracker:write to let it write.`}
          value={agentName}
          onChange={setAgentName}
          placeholder="e.g. checker"
          autoComplete="off"
          className="font-mono"
        />
      )}
      {role.for_person && (
        <Select label="Acts for" value={personId} onChange={setPersonId}>
          <option value="">Choose a person</option>
          <NamedOptions records={persons} />
        </Select>
      )}
      <ScopePicker
        allowed={role.allowed}
        selected={scopes}
        onChange={setScopes}
      />
      <ExpiryPicker value={expiry} onChange={setExpiry} allowSame={false} />
      <TextField
        label="Where will this token be kept?"
        hint="So whoever rotates it next knows where to put the new one."
        value={note}
        onChange={setNote}
        placeholder="e.g. the keychain on the home server"
        maxLength={500}
      />
    </DialogForm>
  );
}

export function RotateTokenForm({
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
  // A named role `<role>:<name>` takes its role's spec.
  const spec = roles.find((r) => r.name === token.role.split(":")[0]);
  const [scopes, setScopes] = useState(token.scopes);
  const [expiry, setExpiry] = useState<Expiry>({ choice: "same", date: "" });
  const mutation = useRotateToken({ mutation: { onSuccess: onIssued } });

  return (
    <DialogForm
      onSubmit={() =>
        mutation.mutate({
          tokenId: token.id,
          data: {
            scopes: spec ? scopes : null,
            expires: expiresField(expiry),
          },
        })
      }
      canSave={scopes.length > 0 && expiryReady(expiry)}
      mutation={mutation}
      errorFallback="Could not rotate the token"
      submitLabel="Rotate Token"
      onCancel={onCancel}
    >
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
      <ExpiryPicker value={expiry} onChange={setExpiry} allowSame />
    </DialogForm>
  );
}

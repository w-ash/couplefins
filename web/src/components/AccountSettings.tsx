import { type FormEvent, useState } from "react";
import {
  useChangePassword,
  useResetPartnerPassword,
} from "@/api/generated/auth/auth";
import { useGetPersons } from "@/api/generated/persons/persons";
import { useIdentityStore } from "@/lib/identity";
import { getPasswordErrors } from "@/lib/password";
import { AppleIdSettings, useAppleEnabled } from "./AppleSignIn";
import { Button } from "./Button";
import { Field, FormError, NewPasswordFields } from "./form";
import { InlineSuccess } from "./InlineSuccess";
import { PasswordInput } from "./PasswordInput";

function ChangeMyPassword() {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [success, setSuccess] = useState(false);

  const mutation = useChangePassword({
    mutation: {
      onSuccess: () => {
        setCurrentPassword("");
        setNewPassword("");
        setConfirmPassword("");
        setSuccess(true);
      },
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSuccess(false);
    if (!canSubmit) return;
    mutation.mutate({
      data: { current_password: currentPassword, new_password: newPassword },
    });
  }

  const { isValid } = getPasswordErrors(newPassword, confirmPassword);
  const canSubmit = currentPassword && isValid && !mutation.isPending;

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <Field label="Current password">
        <PasswordInput
          autoComplete="current-password"
          value={currentPassword}
          onChange={setCurrentPassword}
          disabled={mutation.isPending}
        />
      </Field>
      <NewPasswordFields
        label="New password"
        password={newPassword}
        confirm={confirmPassword}
        onPassword={setNewPassword}
        onConfirm={setConfirmPassword}
        disabled={mutation.isPending}
      />
      <div aria-live="polite" aria-atomic="true">
        <FormError
          error={mutation.error}
          fallback="Failed to change password"
        />
        {success && <InlineSuccess>Password changed</InlineSuccess>}
      </div>
      <Button
        type="submit"
        size="sm"
        disabled={!canSubmit}
        loading={mutation.isPending}
        loadingText="Changing..."
      >
        Change Password
      </Button>
    </form>
  );
}

function ResetPartnerPassword() {
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);
  const { data: persons } = useGetPersons();

  const partner = persons?.find((p) => p.id !== currentPersonId);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [success, setSuccess] = useState(false);

  const mutation = useResetPartnerPassword({
    mutation: {
      onSuccess: () => {
        setNewPassword("");
        setConfirmPassword("");
        setSuccess(true);
      },
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSuccess(false);
    if (!canSubmit) return;
    mutation.mutate({ data: { new_password: newPassword } });
  }

  const { isValid } = getPasswordErrors(newPassword, confirmPassword);
  const canSubmit = isValid && !mutation.isPending;

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Reset {partner?.name ?? "your partner"}'s password. They'll need the new
        password to log in.
      </p>
      <NewPasswordFields
        label={`New password for ${partner?.name ?? "partner"}`}
        password={newPassword}
        confirm={confirmPassword}
        onPassword={setNewPassword}
        onConfirm={setConfirmPassword}
        disabled={mutation.isPending}
      />
      <div aria-live="polite" aria-atomic="true">
        <FormError error={mutation.error} fallback="Failed to reset password" />
        {success && (
          <InlineSuccess>
            {partner?.name ?? "Partner"}'s password has been reset
          </InlineSuccess>
        )}
      </div>
      <Button
        type="submit"
        size="sm"
        disabled={!canSubmit}
        loading={mutation.isPending}
        loadingText="Resetting..."
      >
        Reset Password
      </Button>
    </form>
  );
}

function AppleIdSection() {
  if (!useAppleEnabled()) return null;
  return (
    <>
      <hr className="border-border" />
      <div>
        <h3 className="mb-3 font-medium text-sm text-foreground">
          Sign in with Apple
        </h3>
        <AppleIdSettings />
      </div>
    </>
  );
}

export function AccountSettings() {
  return (
    <div className="space-y-6">
      <div>
        <h3 className="mb-3 font-medium text-sm text-foreground">
          Change my password
        </h3>
        <ChangeMyPassword />
      </div>

      <hr className="border-border" />

      <div>
        <h3 className="mb-3 font-medium text-sm text-foreground">
          Reset partner's password
        </h3>
        <ResetPartnerPassword />
      </div>

      <AppleIdSection />
    </div>
  );
}

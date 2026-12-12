import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useState } from "react";
import {
  getGetMeQueryKey,
  useChangePassword,
  useLogoutEverywhere,
  useResetPartnerPassword,
} from "@/api/generated/auth/auth";
import { useGetPersons } from "@/api/generated/persons/persons";
import { useLoggedOut } from "@/hooks/useLoggedOut";
import { useTemporary } from "@/hooks/useTemporary";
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
  const [success, setSuccess] = useTemporary(false);
  const queryClient = useQueryClient();

  const mutation = useChangePassword({
    mutation: {
      onSuccess: () => {
        // The change unlinks the Apple ID; show it.
        queryClient.invalidateQueries({ queryKey: getGetMeQueryKey() });
        setCurrentPassword("");
        setNewPassword("");
        setConfirmPassword("");
        setSuccess(true);
      },
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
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
  const [ownPassword, setOwnPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [success, setSuccess] = useTemporary(false);

  const mutation = useResetPartnerPassword({
    mutation: {
      onSuccess: () => {
        setOwnPassword("");
        setNewPassword("");
        setConfirmPassword("");
        setSuccess(true);
      },
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    mutation.mutate({
      data: { current_password: ownPassword, new_password: newPassword },
    });
  }

  const { isValid } = getPasswordErrors(newPassword, confirmPassword);
  const canSubmit = ownPassword && isValid && !mutation.isPending;

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Reset {partner?.name ?? "your partner"}'s password. They'll need the new
        password to log in, and every device they're logged in on is logged out.
      </p>
      <Field label="Your password">
        <PasswordInput
          autoComplete="current-password"
          value={ownPassword}
          onChange={setOwnPassword}
          disabled={mutation.isPending}
        />
      </Field>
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

function LogOutEverywhere() {
  const loggedOut = useLoggedOut();
  const mutation = useLogoutEverywhere({ mutation: { onSuccess: loggedOut } });

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Log out on every device, this one included, and unlink your Apple ID.
        Use it if a device is lost or someone else may be logged in as you.
      </p>
      <div aria-live="polite" aria-atomic="true">
        <FormError error={mutation.error} fallback="Failed to log out" />
      </div>
      <Button
        size="sm"
        variant="secondary"
        onClick={() => mutation.mutate()}
        loading={mutation.isPending}
        loadingText="Logging out..."
      >
        Log Out Everywhere
      </Button>
    </div>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="mb-3 font-medium text-sm text-foreground">{title}</h3>
      {children}
    </div>
  );
}

export function AccountSettings() {
  const appleEnabled = useAppleEnabled();
  return (
    <div className="divide-y divide-border *:py-6 *:first:pt-0 *:last:pb-0">
      <Part title="Change my password">
        <ChangeMyPassword />
      </Part>
      <Part title="Reset partner's password">
        <ResetPartnerPassword />
      </Part>
      {appleEnabled && (
        <Part title="Sign in with Apple">
          <AppleIdSettings />
        </Part>
      )}
      <Part title="Log out everywhere">
        <LogOutEverywhere />
      </Part>
    </div>
  );
}

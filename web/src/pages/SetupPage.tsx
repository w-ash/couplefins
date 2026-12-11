import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { getListAuthPersonsQueryKey } from "@/api/generated/auth/auth";
import { useSetupCouple } from "@/api/generated/persons/persons";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { CoupleFinsLogo } from "@/components/CoupleFinsLogo";
import { FormError, NewPasswordFields, TextField } from "@/components/form";
import { ThemeToggle } from "@/components/ThemeToggle";
import { getPasswordErrors } from "@/lib/password";

export function SetupPage() {
  const queryClient = useQueryClient();
  const [name1, setName1] = useState("");
  const [name2, setName2] = useState("");
  const [password1, setPassword1] = useState("");
  const [confirm1, setConfirm1] = useState("");
  const [password2, setPassword2] = useState("");
  const [confirm2, setConfirm2] = useState("");

  const mutation = useSetupCouple({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({
          queryKey: getListAuthPersonsQueryKey(),
        });
      },
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name1.trim() || !name2.trim() || !password1 || !password2) return;
    mutation.mutate({
      data: {
        name1: name1.trim(),
        name2: name2.trim(),
        password1,
        password2,
      },
    });
  }

  const namesMatch =
    name1.trim() !== "" &&
    name1.trim().toLowerCase() === name2.trim().toLowerCase();

  const pw1 = getPasswordErrors(password1, confirm1);
  const pw2 = getPasswordErrors(password2, confirm2);
  const canSubmit = name1.trim() && name2.trim() && pw1.isValid && pw2.isValid;

  return (
    <div className="min-h-screen bg-background">
      <div className="flex justify-end px-6 pt-4">
        <ThemeToggle />
      </div>
      <div className="mx-auto max-w-md px-6 py-12">
        <div className="mb-8 text-center">
          <div className="mb-4 inline-flex items-center justify-center rounded-full bg-primary-muted p-3">
            <CoupleFinsLogo className="size-6 text-primary" />
          </div>
          <h1 className="font-semibold text-2xl text-foreground">
            Welcome to CoupleFins
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Enter both names and passwords to get started.
          </p>
        </div>

        <Card as="form" onSubmit={handleSubmit} className="space-y-5">
          <TextField
            label="Person 1"
            value={name1}
            onChange={setName1}
            placeholder="e.g. Alice"
            required
            disabled={mutation.isPending}
          />
          <NewPasswordFields
            label={name1.trim() ? `${name1.trim()}'s password` : "Password"}
            password={password1}
            confirm={confirm1}
            onPassword={setPassword1}
            onConfirm={setConfirm1}
            disabled={mutation.isPending}
          />

          <hr className="border-border" />

          <TextField
            label="Person 2"
            value={name2}
            onChange={setName2}
            placeholder="e.g. Bob"
            required
            disabled={mutation.isPending}
          />
          <NewPasswordFields
            label={name2.trim() ? `${name2.trim()}'s password` : "Password"}
            password={password2}
            confirm={confirm2}
            onPassword={setPassword2}
            onConfirm={setConfirm2}
            disabled={mutation.isPending}
          />

          {namesMatch && (
            <p role="alert" className="text-sm text-warning">
              Both names are the same — are you sure?
            </p>
          )}
          <FormError error={mutation.error} fallback="Setup failed" />

          <Button
            type="submit"
            disabled={!canSubmit}
            loading={mutation.isPending}
            loadingText="Setting up..."
            fullWidth
          >
            Get Started
          </Button>
        </Card>
      </div>
    </div>
  );
}

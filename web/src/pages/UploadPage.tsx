import { ArrowLeft, Eye, Upload } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { useGetPersons } from "@/api/generated/persons/persons";
import {
  usePostUpload,
  usePostUploadPreview,
  useUploadHistory,
} from "@/api/generated/uploads/uploads";
import { AccountsSettings } from "@/components/AccountsSettings";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Page } from "@/components/Page";
import { Section } from "@/components/Section";
import { SettlementMerchantsEditor } from "@/components/SettlementMerchantsEditor";
import { FileDropZone } from "@/components/upload/FileDropZone";
import { StepIndicator } from "@/components/upload/StepIndicator";
import { TagReferenceGuide } from "@/components/upload/TagReferenceGuide";
import { UploadActionPanel } from "@/components/upload/UploadActionPanel";
import { UploadConfirmedCard } from "@/components/upload/UploadConfirmedCard";
import { UploadError } from "@/components/upload/UploadError";
import { UploadHistory } from "@/components/upload/UploadHistory";
import {
  AdjustmentSkippedNote,
  NewRowsCard,
  RemovedCard,
  ReviewCard,
  UncountedAdvancesWarning,
} from "@/components/upload/UploadPreviewCards";
import { useSetToggle } from "@/hooks/useSetToggle";
import { useUploadProgress } from "@/hooks/useUploadProgress";
import { validateCsvHeaders } from "@/lib/csv-validation";
import { useIdentityStore } from "@/lib/identity";
import { usePersonMaps } from "@/lib/persons";
import { useSaved } from "@/lib/query-keys";

const MAX_CSV_SIZE = 10 * 1024 * 1024;

type Step = "form" | "preview" | "review" | "confirmed";

const STEP_INDEX: Record<Step, number> = {
  form: 0,
  preview: 1,
  review: 1,
  confirmed: 2,
};

export function UploadPage() {
  const personId = useIdentityStore((s) => s.currentPersonId);
  const [file, setFile] = useState<File | null>(null);
  const [headerError, setHeaderError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("form");
  const accepted = useSetToggle();

  const { data: persons } = useGetPersons();
  const { getPersonColor } = usePersonMaps(persons);
  const partner = persons?.find((p) => p.id !== personId);
  const { data: history } = useUploadHistory();

  const previewMutation = usePostUploadPreview({
    mutation: {
      onSuccess: (data) => {
        const changed = data.changed_transactions.map((ct) => ct.existing_id);
        accepted.setAll(changed);
        setStep(changed.length > 0 ? "review" : "preview");
      },
    },
  });
  const uploadMutation = usePostUpload(
    useSaved("uploads", () => setStep("confirmed")),
  );
  const uploadProgress = useUploadProgress(uploadMutation.isPending);
  const preview = previewMutation.data;
  const summary = uploadMutation.data;

  const validatingFile = useRef<File | null>(null);
  function chooseFile(chosen: File) {
    setFile(chosen);
    setHeaderError(null);
    previewMutation.reset();
    validatingFile.current = chosen;
    void validateCsvHeaders(chosen).then((error) => {
      if (validatingFile.current === chosen && error) setHeaderError(error);
    });
  }

  function submitPreview(e: FormEvent) {
    e.preventDefault();
    if (file) previewMutation.mutate({ data: { file } });
  }

  function confirm() {
    if (!file) return;
    uploadMutation.mutate({
      data: {
        file,
        accepted_change_ids: [...accepted.selected],
      },
    });
  }

  function back() {
    if (step === "review") return setStep("preview");
    setStep("form");
    previewMutation.reset();
  }

  function reset() {
    setStep("form");
    previewMutation.reset();
    uploadMutation.reset();
    accepted.clear();
    setFile(null);
    setHeaderError(null);
  }

  const nothingToImport =
    preview !== undefined &&
    preview.new_transactions.length === 0 &&
    preview.changed_transactions.length === 0 &&
    preview.removed_transactions.length === 0;
  const comparing =
    (step === "preview" || step === "review") &&
    preview !== undefined &&
    !nothingToImport;

  return (
    <Page
      width={comparing ? "5xl" : "3xl"}
      icon={<Upload className="size-6" />}
      title="Upload Transactions"
    >
      <StepIndicator current={STEP_INDEX[step]} />

      <Card as="form" onSubmit={submitPreview} className="space-y-6">
        <div>
          <span className="mb-1.5 block font-medium text-sm text-secondary-foreground">
            Monarch CSV
          </span>
          <FileDropZone
            accept=".csv"
            onFile={chooseFile}
            disabled={step !== "form"}
            currentFile={file}
            maxSizeBytes={MAX_CSV_SIZE}
          />
          {headerError && (
            <Banner
              tone="destructive"
              role="alert"
              title={headerError}
              className="mt-2"
            />
          )}
        </div>
        {step === "form" && (
          <Button
            type="submit"
            disabled={!file || !!headerError}
            loading={previewMutation.isPending}
            loadingText="Previewing…"
            icon={<Eye className="size-4" />}
            fullWidth
          >
            Preview CSV
          </Button>
        )}
      </Card>

      <div aria-live="polite" aria-atomic="true">
        {(previewMutation.error || uploadMutation.error) && (
          <UploadError error={previewMutation.error ?? uploadMutation.error} />
        )}
      </div>

      {step === "form" && <TagReferenceGuide />}

      {step === "preview" && nothingToImport && (
        <Section
          icon={Eye}
          title="Already Up to Date"
          className="step-enter mt-6"
        >
          <p className="text-sm text-muted-foreground">
            All transactions already imported — you're up to date.
          </p>
          <UncountedAdvancesWarning rows={preview.uncounted_advances} />
          <AdjustmentSkippedNote
            count={preview.skipped_adjustment_count}
            className="mt-2"
          />
          <Button
            variant="secondary"
            onClick={reset}
            icon={<ArrowLeft className="size-4" />}
            fullWidth
            className="mt-6"
          >
            Back
          </Button>
        </Section>
      )}

      {comparing && (
        <div
          key={step}
          className="step-enter mt-6 grid grid-cols-1 gap-6 md:grid-cols-[1fr_16rem]"
        >
          <div className="space-y-6">
            <UncountedAdvancesWarning rows={preview.uncounted_advances} />
            {step === "preview" && preview.new_transactions.length > 0 && (
              <NewRowsCard
                rows={preview.new_transactions}
                unchangedCount={preview.unchanged_count}
                partner={
                  partner
                    ? { name: partner.name, accent: getPersonColor(partner.id) }
                    : null
                }
              />
            )}
            {step === "review" && (
              <ReviewCard
                changes={preview.changed_transactions}
                accepted={accepted.selected}
                onToggle={accepted.toggle}
              />
            )}
            {preview.removed_transactions.length > 0 && (
              <RemovedCard removed={preview.removed_transactions} />
            )}
          </div>
          <UploadActionPanel
            reviewing={step === "review"}
            preview={preview}
            acceptedCount={accepted.selected.size}
            onToggleAll={(accept) =>
              accept
                ? accepted.setAll(
                    preview.changed_transactions.map((ct) => ct.existing_id),
                  )
                : accepted.clear()
            }
            onConfirm={confirm}
            onBack={back}
            isUploading={uploadMutation.isPending}
            progress={uploadProgress}
          />
        </div>
      )}

      {step === "confirmed" && summary && preview && (
        <UploadConfirmedCard
          summary={summary}
          preview={preview}
          partner={partner}
          history={history?.entries ?? []}
          onReset={reset}
        />
      )}

      <UploadHistory />

      <Section
        id="accounts"
        title="Accounts"
        description="Monarch account labels seen in uploads. Mark a label joint when both of you fund it."
        className="mt-6"
      >
        <AccountsSettings />
      </Section>

      <Section
        id="settlement-merchants"
        title="Settlement Merchants"
        description="Transactions from these merchants can be auto-detected and linked to payments, so they don't inflate your spending totals"
        className="mt-6"
      >
        <SettlementMerchantsEditor />
      </Section>
    </Page>
  );
}

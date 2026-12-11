import { Banner } from "@/components/Banner";

/** The server's reason an upload failed; a reason of several lines becomes a list. */
export function UploadError({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : "An error occurred";
  const lines = message.split("\n");
  if (lines.length === 1) {
    return (
      <Banner
        tone="destructive"
        role="alert"
        title={message}
        className="mt-4"
      />
    );
  }
  return (
    <Banner
      tone="destructive"
      role="alert"
      title="Some rows could not be read"
      className="mt-4"
    >
      <ul className="list-disc space-y-1 pl-4">
        {lines.map((line, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: static error lines
          <li key={i}>{line}</li>
        ))}
      </ul>
    </Banner>
  );
}

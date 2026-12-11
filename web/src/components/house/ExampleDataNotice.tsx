import { FlaskConical } from "lucide-react";
import { Banner } from "@/components/Banner";

/** Tells the reader the House figures are illustrative, not the real ledger. */
export function ExampleDataNotice() {
  return (
    <Banner
      tone="warning"
      role="status"
      icon={FlaskConical}
      title="Example figures"
    >
      <p>
        Alice and Bob are illustrative owners; the real house ledger replaces
        this section by section as it is built.
      </p>
    </Banner>
  );
}

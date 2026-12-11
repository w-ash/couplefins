import { Check, Copy } from "lucide-react";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { useTemporary } from "@/hooks/useTemporary";

/** Runs a copy, then says "Copied" for a moment. The copy itself is the caller's. */
export function CopyButton({
  onCopy,
  label,
  iconOnly = false,
  className,
}: {
  onCopy: () => Promise<void>;
  label: string;
  iconOnly?: boolean;
  className?: string;
}) {
  const [copied, setCopied] = useTemporary(false, 1500);
  async function copy() {
    await onCopy();
    setCopied(true);
  }
  if (iconOnly) {
    return (
      <IconButton
        label={copied ? "Copied" : label}
        icon={copied ? Check : Copy}
        onClick={copy}
        className={className}
      />
    );
  }
  const Icon = copied ? Check : Copy;
  return (
    <Button
      variant="secondary"
      size="sm"
      onClick={copy}
      icon={<Icon className="size-4" aria-hidden />}
      className={className}
    >
      {copied ? "Copied" : label}
    </Button>
  );
}

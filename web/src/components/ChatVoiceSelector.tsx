import { type RadioCardOption, RadioCards } from "@/components/RadioCards";

const VOICES: RadioCardOption<string>[] = [
  {
    value: "fiona",
    label: "Fiona",
    description: "Warm, direct, uses plain language. A CPA from Louisiana.",
  },
  {
    value: "standard",
    label: "Standard",
    description: "Neutral, minimal personality. Just the facts.",
  },
];

export function ChatVoiceSelector({
  currentVoice,
  onPersist,
}: {
  currentVoice: string;
  onPersist: (voice: string) => void;
}) {
  return (
    <RadioCards
      legend="Chat personality"
      hideLegend
      options={VOICES}
      value={currentVoice}
      onChange={onPersist}
    />
  );
}

import { User } from "lucide-react";
import type { UpdatePersonRequest } from "@/api/generated/model";
import {
  useGetPersons,
  useUpdatePerson,
} from "@/api/generated/persons/persons";
import { AccountSettings } from "@/components/AccountSettings";
import { ChatVoiceSelector } from "@/components/ChatVoiceSelector";
import { Page } from "@/components/Page";
import { PersonAccountSettings } from "@/components/PersonAccountSettings";
import { Section } from "@/components/Section";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useFeatures } from "@/hooks/useFeatures";
import { useIdentityStore } from "@/lib/identity";

export function AccountPage() {
  const personId = useIdentityStore((s) => s.currentPersonId);
  const personName = useIdentityStore((s) => s.currentPersonName);
  const { chat } = useFeatures();
  const updatePerson = useUpdatePerson();
  const { data: persons } = useGetPersons();

  const currentVoice =
    persons?.find((p) => p.id === personId)?.chat_voice ?? "fiona";

  function save(data: UpdatePersonRequest) {
    if (personId) updatePerson.mutate({ personId, data });
  }

  return (
    <Page
      width="3xl"
      icon={<User className="size-6" />}
      title={personName ? `${personName}'s Account` : "Account"}
    >
      <div className="space-y-6">
        <Section
          id="account-appearance"
          title="Appearance"
          description="Control how the app looks on your device"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-foreground">Theme</p>
              <p className="text-sm text-muted-foreground">
                Choose light, dark, or match your system
              </p>
            </div>
            <ThemeToggle
              onPersist={(theme) => save({ theme_preference: theme })}
            />
          </div>
        </Section>

        {chat && (
          <Section
            id="account-chat-voice"
            title="Chat personality"
            description="Choose the voice for your chat assistant"
          >
            <ChatVoiceSelector
              currentVoice={currentVoice}
              onPersist={(voice) => save({ chat_voice: voice })}
            />
          </Section>
        )}

        <Section
          id="account-security"
          title="Security"
          description="Passwords, Sign in with Apple, and where you are logged in"
        >
          <AccountSettings />
        </Section>

        <Section
          id="account-export"
          title="Monarch Export"
          description="Account name used when generating adjustment CSVs for Monarch import"
        >
          <PersonAccountSettings filterToPersonId={personId ?? undefined} />
        </Section>
      </div>
    </Page>
  );
}

import { Database, Settings } from "lucide-react";
import { useHealthCheck } from "@/api/generated/health/health";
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
import { TokensSettings } from "@/components/tokens/TokensSettings";
import { useFeatures } from "@/hooks/useFeatures";
import { useScrollToHash } from "@/hooks/useScrollToHash";
import { useIdentityStore } from "@/lib/identity";

/** The signed-in person's account, both people's names, and the service tokens. */
export function SettingsPage() {
  useScrollToHash();
  const personId = useIdentityStore((s) => s.currentPersonId);
  const { chat } = useFeatures();
  const updatePerson = useUpdatePerson();
  const { data: persons } = useGetPersons();
  const { data: health } = useHealthCheck();

  const currentVoice =
    persons?.find((p) => p.id === personId)?.chat_voice ?? "fiona";

  function save(data: UpdatePersonRequest) {
    if (personId) updatePerson.mutate({ personId, data });
  }

  return (
    <Page width="3xl" icon={<Settings className="size-6" />} title="Settings">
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

        <Section
          id="settings-people"
          title="People"
          description="Names and Monarch adjustment account names for CSV export"
        >
          <PersonAccountSettings />
        </Section>

        <Section
          id="settings-tokens"
          title="Tokens"
          description="Each job or agent that calls Couplefins has its own token. Either of you can create, rotate, or revoke any of them."
        >
          <TokensSettings />
        </Section>

        {health && (
          <Section id="settings-system" title="System">
            <div className="flex items-center gap-3 rounded-lg border border-border-muted bg-muted/30 px-4 py-3">
              <Database className="size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0 text-sm">
                <span className="font-medium text-foreground">
                  {health.database_mode}
                </span>
                <span className="ml-2 font-mono text-xs text-muted-foreground">
                  {health.database_host}
                </span>
              </div>
            </div>
          </Section>
        )}
      </div>
    </Page>
  );
}

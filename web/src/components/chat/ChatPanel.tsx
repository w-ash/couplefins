import { MessageSquarePlus, RotateCcw, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router";
import type {
  Answer,
  ChatSSECallbacks,
  ConfirmationPayload,
} from "@/api/chat-sse";
import { sendChatMessage } from "@/api/chat-sse";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import { type ConfirmationState, useChatStore } from "@/lib/chat";
import { EFFORT_API_VALUES, EFFORT_OPTIONS } from "@/lib/effort";
import { SETTINGS_ROUTE, TIERS } from "@/lib/navigation";
import { ChatInput } from "./ChatInput";
import { ChatMessageList } from "./ChatMessageList";
import { SuggestedQuestions } from "./SuggestedQuestions";

// Mirrors the backend cap in src/interface/api/schemas/chat.py.
const MAX_MESSAGES = 50;
const LIMIT_FULL_MESSAGE =
  "This conversation is full. Start a new one to continue.";

const closePanel = () => useChatStore.getState().setPanelOpen(false);

// The coarse UI section the user is on, keyed by first path segment and
// derived from the nav registry (index route → dashboard). Only nav
// sections are emitted; anything else (/ask) sends no page and
// degrades to the static core + tool search. Section names must match
// _PAGE_TOOL_HINTS in src/application/chat/registry.py — the server
// ignores any it doesn't route tools for.
const SECTION_BY_SEGMENT: Record<string, string> = Object.fromEntries(
  [...TIERS.flatMap((tier) => tier.routes), SETTINGS_ROUTE].map((route) => {
    const segment = route.to.split("/").filter(Boolean)[0] ?? "";
    return [segment, segment || "dashboard"] as const;
  }),
);

function pageSection(pathname: string): string | undefined {
  // Lowercased: React Router matches routes case-insensitively, so /Budget
  // renders the page and must carry the same section signal as /budget.
  const segment = pathname.split("/").filter(Boolean)[0]?.toLowerCase() ?? "";
  return SECTION_BY_SEGMENT[segment];
}

// The in-flight assistant message is appended to the store before the
// stream starts, and a stopped stream can leave one with no text. Neither
// may reach the API: the request rejects an empty content field, and an
// empty trailing assistant turn is a prefill, which the model rejects.
// Nothing is lost — only text is ever sent, so a turn with none carries
// no history, and tool calls and code blocks are never serialized here.
function buildApiMessages() {
  return useChatStore
    .getState()
    .messages.filter(
      (m) => !m.error && !(m.role === "assistant" && !m.content.trim()),
    )
    .map((m) => ({ role: m.role, content: m.content }));
}

/** Where the server's answer leaves a card. A cancel with no answer changed nothing, so it is offered again. */
function stateAfter(answer: Answer, approved: boolean): ConfirmationState {
  if (answer === "accepted") return approved ? "confirmed" : "cancelled";
  return answer === "unknown" && approved ? "unknown" : "pending";
}

function buildCallbacks(
  assistantId: string,
  confirmation?: ConfirmationPayload,
): ChatSSECallbacks {
  return {
    onAnswer: (answer) => {
      if (!confirmation) return;
      const { action_id, approved } = confirmation;
      useChatStore
        .getState()
        .setConfirmationState(action_id, stateAfter(answer, approved));
    },
    onToken: (t) => useChatStore.getState().appendToken(assistantId, t),
    onToolStart: (name, id, kind) =>
      useChatStore.getState().addToolCall(assistantId, id, name, kind),
    onToolResult: (toolUseId, result, isError) =>
      useChatStore
        .getState()
        .setToolResult(assistantId, toolUseId, result, isError),
    onCodeStart: (id, command) =>
      useChatStore.getState().addCodeExecution(assistantId, id, command),
    onCodeResult: (id, stdout, stderr, returnCode) =>
      useChatStore
        .getState()
        .setCodeResult(assistantId, id, stdout, stderr, returnCode),
    onDone: () => useChatStore.getState().completeMessage(assistantId),
    onError: (code, message) =>
      useChatStore.getState().setMessageError(assistantId, code, message),
  };
}

function startStream(
  assistantId: string,
  page?: string,
  confirmation?: ConfirmationPayload,
) {
  const controller = new AbortController();
  useChatStore.getState().setAbortController(controller);

  void sendChatMessage({
    messages: buildApiMessages(),
    callbacks: buildCallbacks(assistantId, confirmation),
    signal: controller.signal,
    confirmation,
    effort: EFFORT_API_VALUES[useChatStore.getState().effort],
    page,
  });
}

export function ChatPanel({ fullScreen = false }: { fullScreen?: boolean }) {
  const messages = useChatStore((s) => s.messages);
  const isStreaming = useChatStore((s) => s.isStreaming);
  const abortController = useChatStore((s) => s.abortController);
  const effort = useChatStore((s) => s.effort);
  const setEffort = useChatStore((s) => s.setEffort);
  const [limitError, setLimitError] = useState<string | null>(null);
  const page = pageSection(useLocation().pathname);

  const sendQuestion = useCallback(
    (text: string) => {
      const store = useChatStore.getState();
      if (store.isStreaming) return;

      if (store.messages.length >= MAX_MESSAGES) {
        setLimitError(LIMIT_FULL_MESSAGE);
        return;
      }

      setLimitError(null);
      store.addUserMessage(text);
      const assistantId = store.startAssistantMessage();
      startStream(assistantId, page);
    },
    [page],
  );

  const handleRegenerate = useCallback(() => {
    const store = useChatStore.getState();
    if (store.isStreaming) return;
    const last = store.messages.at(-1);
    if (last?.role !== "assistant") return;

    store.removeLastAssistantMessage();
    const assistantId = store.startAssistantMessage();
    startStream(assistantId, page);
  }, [page]);

  const handleNewConversation = useCallback(() => {
    const ctrl = useChatStore.getState().abortController;
    ctrl?.abort();
    useChatStore.getState().clearMessages();
    setLimitError(null);
  }, []);

  const settle = useCallback(
    (actionId: string, approved: boolean) => {
      const store = useChatStore.getState();
      if (store.isStreaming) return;

      store.setConfirmationState(
        actionId,
        approved ? "confirming" : "cancelling",
      );
      startStream(store.startAssistantMessage(), page, {
        action_id: actionId,
        approved,
      });
    },
    [page],
  );
  const handleConfirm = useCallback(
    (actionId: string) => settle(actionId, true),
    [settle],
  );
  const handleCancel = useCallback(
    (actionId: string) => settle(actionId, false),
    [settle],
  );

  const handleStop = useCallback(() => {
    abortController?.abort();
    useChatStore.getState().stopStreaming();
  }, [abortController]);

  // Escape closes the panel (not on full-screen mobile)
  useKeyboardShortcut(["Escape"], closePanel, {
    enabled: !fullScreen,
    inFields: true,
  });

  // Abort streaming on unmount to avoid wasted network/CPU
  useEffect(() => {
    return () => {
      const ctrl = useChatStore.getState().abortController;
      ctrl?.abort();
    };
  }, []);

  const hasMessages = messages.length > 0;
  const canRegenerate = !isStreaming && messages.at(-1)?.role === "assistant";
  const showNewConversation = hasMessages || limitError !== null;

  return (
    <div className="flex h-full flex-col">
      {!fullScreen && (
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-medium text-foreground">Ask</h2>
          <IconButton label="Close chat" icon={X} onClick={closePanel} />
        </div>
      )}

      {hasMessages ? (
        <ChatMessageList
          messages={messages}
          onConfirm={handleConfirm}
          onCancel={handleCancel}
        />
      ) : (
        <SuggestedQuestions onSelect={sendQuestion} />
      )}

      {(showNewConversation || canRegenerate) && (
        <div className="flex flex-col gap-2 border-t border-border px-4 py-3">
          {limitError && <InlineError>{limitError}</InlineError>}
          <div className="flex items-center justify-between gap-2">
            {showNewConversation ? (
              <Button
                size="sm"
                variant={limitError ? "primary" : "secondary"}
                onClick={handleNewConversation}
                icon={<MessageSquarePlus className="size-3.5" />}
              >
                New conversation
              </Button>
            ) : (
              <span />
            )}
            {canRegenerate && (
              <Button
                size="sm"
                variant="secondary"
                onClick={handleRegenerate}
                icon={<RotateCcw className="size-3.5" />}
              >
                Regenerate
              </Button>
            )}
          </div>
        </div>
      )}

      <div className="flex items-center justify-between gap-2 px-4 pt-2">
        <span className="text-xs text-muted-foreground">Effort</span>
        <SegmentedControl
          size="sm"
          shape="pill"
          options={EFFORT_OPTIONS}
          value={effort}
          onChange={setEffort}
        />
      </div>
      <ChatInput
        onSubmit={sendQuestion}
        isStreaming={isStreaming}
        onStop={handleStop}
      />
    </div>
  );
}

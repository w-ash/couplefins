import { create } from "zustand";
import { type EffortChoice, getStoredEffort, storeEffort } from "@/lib/effort";

export type ToolKind = "read" | "write" | "agentic";

export interface ToolCall {
  id: string;
  name: string;
  kind: ToolKind;
  result?: unknown;
  isError?: boolean;
}

export interface CodeExecution {
  id: string;
  command: string;
  stdout?: string;
  stderr?: string;
  returnCode?: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  isStreaming?: boolean;
  error?: { code: string; message: string };
  toolCalls?: ToolCall[];
  codeExecutions?: CodeExecution[];
}

/**
 * Where a proposed change stands: waiting for the person, being sent, or settled.
 * `unknown` is a confirm with no answer, which the server may have saved.
 */
export type ConfirmationState =
  | "pending"
  | "confirming"
  | "cancelling"
  | "confirmed"
  | "cancelled"
  | "unknown";

interface ChatState {
  messages: ChatMessage[];
  isStreaming: boolean;
  abortController: AbortController | null;
  isPanelOpen: boolean;
  confirmationStates: Record<string, ConfirmationState>;
  effort: EffortChoice;
  setEffort: (choice: EffortChoice) => void;

  addUserMessage: (text: string) => string;
  startAssistantMessage: () => string;
  appendToken: (id: string, text: string) => void;
  addToolCall: (
    messageId: string,
    toolId: string,
    name: string,
    kind: ToolKind,
  ) => void;
  setToolResult: (
    messageId: string,
    toolId: string,
    result: unknown,
    isError: boolean,
  ) => void;
  addCodeExecution: (
    messageId: string,
    codeId: string,
    command: string,
  ) => void;
  setCodeResult: (
    messageId: string,
    codeId: string,
    stdout: string,
    stderr: string,
    returnCode: number,
  ) => void;
  completeMessage: (id: string) => void;
  stopStreaming: () => void;
  setMessageError: (id: string, code: string, message: string) => void;
  removeLastAssistantMessage: () => void;
  setAbortController: (c: AbortController | null) => void;
  setPanelOpen: (open: boolean) => void;
  togglePanel: () => void;
  clearMessages: () => void;
  setConfirmationState: (actionId: string, state: ConfirmationState) => void;
}

function updateMessage(
  messages: ChatMessage[],
  id: string,
  updater: (msg: ChatMessage) => ChatMessage,
): ChatMessage[] {
  return messages.map((m) => (m.id === id ? updater(m) : m));
}

export const useChatStore = create<ChatState>()((set) => ({
  messages: [],
  isStreaming: false,
  abortController: null,
  isPanelOpen: false,
  confirmationStates: {},
  effort: getStoredEffort(),

  setEffort: (choice) => {
    storeEffort(choice);
    set({ effort: choice });
  },

  addUserMessage: (text) => {
    const id = crypto.randomUUID();
    set((s) => ({
      messages: [...s.messages, { id, role: "user" as const, content: text }],
    }));
    return id;
  },

  startAssistantMessage: () => {
    const id = crypto.randomUUID();
    set((s) => ({
      messages: [
        ...s.messages,
        { id, role: "assistant" as const, content: "", isStreaming: true },
      ],
      isStreaming: true,
    }));
    return id;
  },

  appendToken: (id, text) =>
    set((s) => ({
      messages: updateMessage(s.messages, id, (m) => ({
        ...m,
        content: m.content + text,
      })),
    })),

  addToolCall: (messageId, toolId, name, kind) =>
    set((s) => ({
      messages: updateMessage(s.messages, messageId, (m) => ({
        ...m,
        toolCalls: [...(m.toolCalls ?? []), { id: toolId, name, kind }],
      })),
    })),

  setToolResult: (messageId, toolId, result, isError) =>
    set((s) => ({
      messages: updateMessage(s.messages, messageId, (m) => ({
        ...m,
        toolCalls: (m.toolCalls ?? []).map((tc) =>
          tc.id === toolId ? { ...tc, result, isError } : tc,
        ),
      })),
    })),

  addCodeExecution: (messageId, codeId, command) =>
    set((s) => ({
      messages: updateMessage(s.messages, messageId, (m) => ({
        ...m,
        codeExecutions: [...(m.codeExecutions ?? []), { id: codeId, command }],
      })),
    })),

  setCodeResult: (messageId, codeId, stdout, stderr, returnCode) =>
    set((s) => ({
      messages: updateMessage(s.messages, messageId, (m) => ({
        ...m,
        codeExecutions: (m.codeExecutions ?? []).map((ce) =>
          ce.id === codeId ? { ...ce, stdout, stderr, returnCode } : ce,
        ),
      })),
    })),

  completeMessage: (id) =>
    set((s) => ({
      messages: updateMessage(s.messages, id, (m) => ({
        ...m,
        isStreaming: false,
      })),
      isStreaming: false,
      abortController: null,
    })),

  // Aborting is swallowed by the SSE reader, so neither `completeMessage`
  // nor `setMessageError` runs — the stop button has to settle the message
  // itself, keeping whatever text had already streamed in.
  stopStreaming: () =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.isStreaming ? { ...m, isStreaming: false } : m,
      ),
      isStreaming: false,
      abortController: null,
    })),

  setMessageError: (id, code, message) =>
    set((s) => ({
      messages: updateMessage(s.messages, id, (m) => ({
        ...m,
        isStreaming: false,
        error: { code, message },
      })),
      isStreaming: false,
      abortController: null,
    })),

  removeLastAssistantMessage: () =>
    set((s) => {
      const last = s.messages.at(-1);
      if (last?.role !== "assistant") return s;
      return { messages: s.messages.slice(0, -1) };
    }),

  setAbortController: (c) => set({ abortController: c }),

  setPanelOpen: (open) => set({ isPanelOpen: open }),

  togglePanel: () => set((s) => ({ isPanelOpen: !s.isPanelOpen })),

  clearMessages: () =>
    set({
      messages: [],
      isStreaming: false,
      abortController: null,
      confirmationStates: {},
    }),

  setConfirmationState: (actionId, state) =>
    set((s) => ({
      confirmationStates: { ...s.confirmationStates, [actionId]: state },
    })),
}));

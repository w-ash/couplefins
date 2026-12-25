/**
 * SSE client for the chat endpoint. It uses fetch and a ReadableStream, not
 * EventSource, because the endpoint is a POST.
 */

import { apiError } from "@/api/client";
import type { ToolKind } from "@/lib/chat";
import { localISODate } from "@/lib/format";

const TERMINAL_TYPES = new Set(["done", "error"]);

/**
 * How the server took a request: `accepted`, and any confirmation in it is carried out;
 * `refused`, and nothing changed; or `unknown`, with no answer or a server failure.
 */
export type Answer = "accepted" | "refused" | "unknown";

export interface ChatSSECallbacks {
  /** Runs once per request, before the reply streams. */
  onAnswer?: (answer: Answer) => void;
  onToken: (text: string) => void;
  onToolStart: (name: string, id: string, kind: ToolKind) => void;
  onToolResult: (id: string, summary: unknown, isError: boolean) => void;
  onCodeStart: (id: string, command: string) => void;
  onCodeResult: (
    id: string,
    stdout: string,
    stderr: string,
    returnCode: number,
  ) => void;
  onDone: () => void;
  onError: (code: string, message: string) => void;
}

function parseSSELine(line: string): Record<string, unknown> | null {
  if (!line.startsWith("data: ")) return null;
  try {
    return JSON.parse(line.slice(6)) as Record<string, unknown>;
  } catch {
    return null;
  }
}

async function readSSEStream(
  response: Response,
  onEvent: (event: Record<string, unknown>) => void,
  signal?: AbortSignal,
): Promise<{ completed: boolean }> {
  const reader = response.body?.getReader();
  if (!reader) throw new Error("Response body is not readable");

  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        const event = parseSSELine(trimmed);
        if (event) {
          if (TERMINAL_TYPES.has(event.type as string)) completed = true;
          onEvent(event);
        }
      }
    }

    if (buffer.trim()) {
      const event = parseSSELine(buffer.trim());
      if (event) {
        if (TERMINAL_TYPES.has(event.type as string)) completed = true;
        onEvent(event);
      }
    }
  } catch (error) {
    if (signal?.aborted) return { completed: true };
    throw error;
  }

  return { completed };
}

function handleChatEvents(callbacks: ChatSSECallbacks) {
  return (event: Record<string, unknown>) => {
    switch (event.type) {
      case "token":
        callbacks.onToken(event.text as string);
        break;
      case "tool_start":
        callbacks.onToolStart(
          event.name as string,
          event.id as string,
          event.kind as ToolKind,
        );
        break;
      case "tool_result":
        callbacks.onToolResult(
          event.id as string,
          event.summary,
          (event.is_error as boolean) ?? false,
        );
        break;
      case "code_start":
        callbacks.onCodeStart(event.id as string, event.command as string);
        break;
      case "code_result":
        callbacks.onCodeResult(
          event.id as string,
          event.stdout as string,
          event.stderr as string,
          event.return_code as number,
        );
        break;
      case "done":
        callbacks.onDone();
        break;
      case "error":
        callbacks.onError(event.code as string, event.message as string);
        break;
    }
  };
}

export interface ConfirmationPayload {
  action_id: string;
  approved: boolean;
}

/**
 * Posts the conversation and streams the reply into `callbacks`; every failure goes to
 * them too, and an abort is no failure. Optional fields left out are not sent.
 */
export async function sendChatMessage({
  messages,
  callbacks,
  signal,
  confirmation,
  effort,
  page,
}: {
  messages: { role: "user" | "assistant"; content: string }[];
  callbacks: ChatSSECallbacks;
  signal: AbortSignal;
  confirmation?: ConfirmationPayload;
  effort?: string;
  page?: string;
}): Promise<void> {
  let response: Response;
  try {
    response = await fetch("/api/v1/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages,
        client_date: localISODate(),
        confirmation,
        effort,
        page,
      }),
      signal,
    });
  } catch {
    callbacks.onAnswer?.("unknown");
    if (!signal.aborted) {
      callbacks.onError(
        "NETWORK_ERROR",
        "Could not reach the server. Check your connection.",
      );
    }
    return;
  }

  if (!response.ok) {
    callbacks.onAnswer?.(response.status < 500 ? "refused" : "unknown");
    const error = await apiError(
      response,
      "REQUEST_FAILED",
      `HTTP ${response.status}`,
    );
    callbacks.onError(error.code, error.message);
    return;
  }
  callbacks.onAnswer?.("accepted");

  try {
    const { completed } = await readSSEStream(
      response,
      handleChatEvents(callbacks),
      signal,
    );

    if (!completed && !signal.aborted) {
      callbacks.onError(
        "STREAM_ENDED",
        "Response stream ended unexpectedly. Please try again.",
      );
    }
  } catch (error) {
    if (signal.aborted) return;
    callbacks.onError(
      "STREAM_ERROR",
      error instanceof Error ? error.message : "Stream reading failed",
    );
  }
}

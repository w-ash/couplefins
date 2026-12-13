import { useHealthCheck } from "@/api/generated/health/health";

/** What this server turns on: chat when it has a model key. */
export function useFeatures(): { chat: boolean } {
  const { data } = useHealthCheck();
  return { chat: data?.chat_available === true };
}

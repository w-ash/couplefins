import { useHealthCheck } from "@/api/generated/health/health";

/** What this server turns on: chat when it has a model key, and the work tracker. */
export function useFeatures(): { chat: boolean; tracker: boolean } {
  const { data } = useHealthCheck();
  return {
    chat: data?.chat_available === true,
    tracker: data?.tracker_open === true,
  };
}

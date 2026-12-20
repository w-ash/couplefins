import { useGetHomePickers } from "@/api/generated/home/home";

/** The choices Home's pickers offer, read again after five minutes. */
export const useHomePickers = () =>
  useGetHomePickers({ query: { staleTime: 5 * 60_000 } });

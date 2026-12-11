import type { PersonResponse } from "@/api/generated/model";

export const ALICE_ID = "00000000-0000-0000-0000-000000000001";
export const BOB_ID = "00000000-0000-0000-0000-000000000002";

export function makePerson(
  overrides: Partial<PersonResponse> & Pick<PersonResponse, "id" | "name">,
): PersonResponse {
  return {
    adjustment_account: "",
    theme_preference: "system",
    chat_voice: "fiona",
    apple_linked: false,
    ...overrides,
  };
}

export const ALICE = makePerson({ id: ALICE_ID, name: "Alice" });
export const BOB = makePerson({ id: BOB_ID, name: "Bob" });
export const PERSONS = [ALICE, BOB];

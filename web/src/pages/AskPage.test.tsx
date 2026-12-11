import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { useChatStore } from "@/lib/chat";
import { renderWithProviders, screen } from "@/test/test-utils";
import { AskPage } from "./AskPage";

describe("AskPage", () => {
  it("goes home without opening chat when the server has no chat", async () => {
    useChatStore.getState().setPanelOpen(false);
    renderWithProviders(
      <Routes>
        <Route path="/" element={<p>Home</p>} />
        <Route path="/ask" element={<AskPage />} />
      </Routes>,
      { routerProps: { initialEntries: ["/ask"] } },
    );
    expect(await screen.findByText("Home")).toBeInTheDocument();
    expect(useChatStore.getState().isPanelOpen).toBe(false);
  });
});

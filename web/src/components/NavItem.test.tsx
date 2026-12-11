import { Upload } from "lucide-react";
import { describe, expect, it } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { NavItem } from "./NavItem";

const route = { to: "/upload", label: "Upload", icon: Upload };

describe("NavItem", () => {
  it("links to its route", () => {
    renderWithProviders(<NavItem route={route} />);
    expect(screen.getByRole("link", { name: "Upload" })).toHaveAttribute(
      "href",
      "/upload",
    );
  });

  it("marks the current page", () => {
    renderWithProviders(<NavItem route={route} />, {
      routerProps: { initialEntries: ["/upload"] },
    });
    expect(screen.getByRole("link", { name: "Upload" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("does not mark another page", () => {
    renderWithProviders(<NavItem route={route} />, {
      routerProps: { initialEntries: ["/settings"] },
    });
    expect(screen.getByRole("link", { name: "Upload" })).not.toHaveAttribute(
      "aria-current",
    );
  });
});

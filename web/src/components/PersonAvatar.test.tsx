import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AvatarTone } from "@/api/generated/model";
import { getPersonAccentColor } from "@/lib/persons";
import { PersonAvatar } from "./PersonAvatar";

function avatar(ui: Parameters<typeof PersonAvatar>[0]) {
  return render(<PersonAvatar {...ui} />).container.firstElementChild;
}

describe("PersonAvatar", () => {
  it.each([
    ["xs", ["size-5.5", "text-[10px]", "font-bold"]],
    ["sm", ["size-7", "text-xs", "font-semibold"]],
    ["md", ["size-8", "text-sm", "font-semibold"]],
    ["lg", ["size-10", "font-semibold"]],
    ["xl", ["size-12", "text-lg", "font-semibold"]],
  ] as const)("size %s is %s", (size, classes) => {
    expect(avatar({ name: "Alice", index: 0, size })).toHaveClass(...classes);
  });

  it("draws a person's initial on their color, as a circle", () => {
    const el = avatar({ name: "bob", index: 1, size: "sm" });
    expect(el).toHaveTextContent("B");
    expect(el).toHaveClass(
      "rounded-full",
      "bg-person-1-muted",
      "text-person-1-muted-foreground",
    );
    expect(el).toHaveAttribute("aria-hidden", "true");
  });

  it.each([
    ["person_0", "rounded-full", "bg-person-0-muted"],
    ["person_1", "rounded-full", "bg-person-1-muted"],
    ["both", "rounded-full", "bg-household-muted"],
    ["firm", "rounded-md", "bg-muted"],
    ["place", "rounded-md", "bg-muted"],
    ["agent", "rounded-full", "bg-primary"],
  ] as [AvatarTone, string, string][])(
    "draws the server's %s tone %s on %s",
    (tone, shape, fill) => {
      const el = avatar({ avatar: { initials: "A+B", tone }, size: "xs" });
      expect(el).toHaveTextContent("A+B");
      expect(el).toHaveClass(shape, fill);
    },
  );

  it("tightens three initials at xs, and only there", () => {
    expect(
      avatar({ avatar: { initials: "A+B", tone: "both" }, size: "xs" }),
    ).toHaveClass("tracking-tighter");
    expect(
      avatar({ avatar: { initials: "SR", tone: "firm" }, size: "xs" }),
    ).not.toHaveClass("tracking-tighter");
    expect(
      avatar({ avatar: { initials: "A+B", tone: "both" }, size: "sm" }),
    ).not.toHaveClass("tracking-tighter");
  });

  it("takes the server's two person tones from the person colors", () => {
    for (const index of [0, 1]) {
      const el = avatar({
        avatar: { initials: "A", tone: index === 0 ? "person_0" : "person_1" },
        size: "sm",
      });
      expect(el).toHaveClass(...getPersonAccentColor(index).split(" "));
    }
  });
});

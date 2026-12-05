import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button } from "@/components/ui/button";

// Y12 (v7 plan): the phone rules in index.css select buttons by data-variant and data-size; jsdom does not apply
// media queries, so these tests check the hooks the CSS needs and that the rules stay phone-only.
describe("touch and reading size on a phone (Y12)", () => {
  it("buttons expose their variant and size for the phone rules", () => {
    render(<>
      <Button>Save</Button>
      <Button variant="link">Read more</Button>
      <Button size="icon-sm" aria-label="Close">x</Button>
    </>);
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute("data-variant", "default");
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute("data-size", "default");
    expect(screen.getByRole("button", { name: "Read more" })).toHaveAttribute("data-variant", "link");
    expect(screen.getByRole("button", { name: "Close" })).toHaveAttribute("data-size", "icon-sm");
  });

  it("the 44 px and 16 px rules apply below 48rem only", () => {
    const css = readFileSync(resolve(__dirname, "../index.css"), "utf-8");
    const block = css.slice(css.indexOf("@media (width < 48rem)"));
    expect(block).toContain('[data-slot="button"]:not([data-variant="link"])');
    expect(block).toContain("min-height: 2.75rem");
    expect(block).toContain("font-size: 1rem");
  });
});

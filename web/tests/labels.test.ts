import { describe, expect, it } from "vitest";

import { ago } from "../src/domain/labels";

const NOW = Date.parse("2026-12-02T12:00:00Z");
const before = (minutes: number): string => new Date(NOW - minutes * 60_000).toISOString();

describe("ago : âge court d'une carte, comme la maquette v5", () => {
  it.each([
    [0, "à l'instant"],
    [0.4, "à l'instant"],
    [1, "1 min"],
    [59, "59 min"],
    [60, "1 h"],
    [47 * 60, "47 h"],
    [48 * 60, "2 j"],
    [10 * 24 * 60, "10 j"],
  ])("%s min avant donne « %s »", (minutes, expected) => {
    expect(ago(before(minutes), NOW)).toBe(expected);
  });

  it("donne « à l'instant » pour une date invalide ou dans le futur", () => {
    expect(ago("pas une date", NOW)).toBe("à l'instant");
    expect(ago(before(-30), NOW)).toBe("à l'instant");
  });
});

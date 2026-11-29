import { describe, expect, it } from "vitest";
import { angleArc, fitBox, splitFigureMarkers } from "./figure";

describe("figure geometry", () => {
  it("fits points into a box with a margin and flips y", () => {
    const fit = fitBox({ A: [0, 0], B: [4, 0], C: [0, 2] }, 200, 20);
    const a = fit.map([0, 0]), b = fit.map([4, 0]), c = fit.map([0, 2]);
    expect(a[0]).toBeCloseTo(20);
    expect(b[0]).toBeCloseTo(180);
    expect(c[1]).toBeLessThan(a[1]); // ось y вверх → на экране выше
    expect(fit.height).toBeGreaterThan(0);
  });
  it("draws the smaller arc between two rays", () => {
    const arc = angleArc([0, 0], [10, 0], [0, 10], 5);
    expect(arc.sweep).toBeCloseTo(Math.PI / 2);
    const back = angleArc([0, 0], [0, 10], [10, 0], 5);
    expect(back.sweep).toBeCloseTo(Math.PI / 2);
    expect(arc.path.startsWith("M")).toBe(true);
  });
  it("splits explanation text by figure markers", () => {
    expect(splitFigureMarkers("до [[figure:a]] после")).toEqual(["до ", { figure: "a" }, " после"]);
    expect(splitFigureMarkers("без чертежей")).toEqual(["без чертежей"]);
  });
});

import { describe, expect, it } from "vitest";
import { heatColor, needText, verdictText } from "./maths";

describe("heat map colour", () => {
  it("is grey when the topic was never met", () => {
    expect(heatColor(undefined)).toBe("bg-zinc-200 dark:bg-zinc-700");
    expect(heatColor({ attempts: 0, recent: [], mastered: false })).toBe("bg-zinc-200 dark:bg-zinc-700");
  });
  it("is green when mastered", () => expect(heatColor({ attempts: 12, recent: [true], mastered: true })).toBe("bg-emerald-500"));
  it("goes from red to lime by the share of right answers among the recent ones", () => {
    expect(heatColor({ attempts: 4, recent: [false, false, true, false], mastered: false })).toBe("bg-red-400");
    expect(heatColor({ attempts: 4, recent: [true, true, false, true, false], mastered: false })).toBe("bg-amber-300");
    expect(heatColor({ attempts: 5, recent: [true, true, true, true, true], mastered: false })).toBe("bg-lime-300");
  });
});

describe("texts", () => {
  it("says how many right answers in a row are left", () => {
    expect(needText(7, 10, false)).toBe("осталось 3 подряд");
    expect(needText(0, 10, false)).toBe("осталось 10 подряд");
    expect(needText(10, 10, true)).toBe("освоено");
  });
  it("names the verdict, using the server hint for form and unclear", () => {
    expect(verdictText("right", "")).toBe("Верно!");
    expect(verdictText("wrong", "")).toBe("Неверно — разберём с Математиком.");
    expect(verdictText("form", "упрости до конца")).toBe("упрости до конца");
    expect(verdictText("unclear", "запиши иначе")).toBe("запиши иначе");
  });
});

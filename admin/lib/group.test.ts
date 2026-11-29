import { describe, expect, it } from "vitest";
import { seatsView, sizeOptions, groupChoices } from "./group";

describe("group", () => {
  it("group size is 2..5", () => expect(sizeOptions()).toEqual([2, 3, 4, 5]));
  it("shows empty seats up to group size", () => {
    const seats = seatsView(3, [{ seat: 2, name: "Маша" }]);
    expect(seats.map((s) => s.student?.name ?? null)).toEqual([null, "Маша", null]);
  });
});

describe("group switcher", () => {
  it("lists groups in creation order and marks the active one", () => {
    const groups = [{ id: "a", name: "Понедельник", size: 3 }, { id: "b", name: "Пятница", size: 2 }];
    expect(groupChoices(groups, "b")).toEqual([
      { id: "a", label: "Понедельник", active: false }, { id: "b", label: "Пятница", active: true }]);
  });
});

import { describe, expect, it } from "vitest";
import { MAX_TRIES, reconnectDelay } from "./reconnect";

describe("terminal reconnect", () => {
  it("reconnects after a dropped connection, waiting longer each time (up to 10 s)", () => {
    expect(reconnectDelay(1006, 0)).toBe(1000);
    expect(reconnectDelay(1006, 1)).toBe(2000);
    expect(reconnectDelay(1001, 3)).toBe(8000);
    expect(reconnectDelay(1012, 6)).toBe(10000);
  });

  it("gives up after about two minutes — then the button", () => {
    expect(reconnectDelay(1006, MAX_TRIES)).toBeNull();
  });

  it("does not reconnect when the shell ended or access is denied", () => {
    for (const code of [4000, 4401, 4403]) expect(reconnectDelay(code, 0)).toBeNull();
  });
});

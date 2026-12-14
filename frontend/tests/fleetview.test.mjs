// Run: node --test frontend/tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { makeView, batteryLevel, stateStyle, reservedAisles, robotSummary } from "../js/fleetview.js";

const floor = { width: 14, height: 10 };

test("world to canvas flips y and keeps aspect ratio", () => {
  const v = makeView(floor, 720, 520, 10);
  const origin = v.toCanvas(0, 0);
  const corner = v.toCanvas(14, 10);
  assert.equal(origin.x, 10);
  assert.ok(Math.abs(origin.y - (10 + 10 * v.scale)) < 1e-9);
  assert.ok(Math.abs(corner.x - (10 + 14 * v.scale)) < 1e-9);
  assert.ok(Math.abs(corner.y - 10) < 1e-9);
  assert.ok(14 * v.scale <= 700 && 10 * v.scale <= 500);
});

test("canvas to world inverts world to canvas", () => {
  const v = makeView(floor, 720, 520, 10);
  const p = v.toCanvas(4.5, 3.3);
  const w = v.toWorld(p.x, p.y);
  assert.ok(Math.abs(w.x - 4.5) < 1e-9 && Math.abs(w.y - 3.3) < 1e-9);
});

test("clicks outside the floor are rejected", () => {
  const v = makeView(floor, 720, 520, 10);
  assert.equal(v.toWorld(2, 2), null);
});

test("battery levels match the monitor thresholds (simulated battery)", () => {
  assert.equal(batteryLevel(80), "ok");
  assert.equal(batteryLevel(24.9), "low");
  assert.equal(batteryLevel(9.9), "critical");
  assert.equal(batteryLevel(-1), "unknown");
});

test("every fleet state has a style, unknown falls back", () => {
  for (const s of ["IDLE", "BUSY", "CHARGING", "PAUSED", "ESTOP", "FAULT", "DOWN"]) {
    assert.ok(stateStyle(s).color.startsWith("#"), s);
  }
  assert.equal(stateStyle("WHAT").label, "WHAT");
});

test("reservations become an aisle -> robot map", () => {
  assert.deepEqual(reservedAisles(["aisle1=robot2", "aisle3=robot1"]), { aisle1: "robot2", aisle3: "robot1" });
  assert.deepEqual(reservedAisles([]), {});
});

test("robot summary says what it is doing in plain words", () => {
  assert.equal(robotSummary({ state: "BUSY", task_id: 7, step: "NAV to dock (1.5, 1.0)", waiting_for: "" }),
    "task 7 · NAV to dock (1.5, 1.0)");
  assert.equal(robotSummary({ state: "BUSY", task_id: 7, step: "ACQUIRE aisle1", waiting_for: "aisle1" }),
    "task 7 · waiting for aisle1");
  assert.equal(robotSummary({ state: "IDLE", task_id: 0, step: "", waiting_for: "" }), "idle");
});

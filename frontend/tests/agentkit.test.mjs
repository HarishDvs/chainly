import { test } from "node:test";
import assert from "node:assert/strict";
import { esc, movingAverage, linePath, urgencyOf, coverText, supplierCost } from "../js/agentkit.js";

test("esc escapes html", () => {
  assert.equal(esc(`<a href="x">&'`), "&lt;a href=&quot;x&quot;&gt;&amp;&#39;");
  assert.equal(esc(null), "");
});

test("movingAverage uses a trailing window and starts once the window is full", () => {
  assert.deepEqual(movingAverage([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
  assert.deepEqual(movingAverage([], 7), []);
});

test("linePath maps values into the box and skips nulls", () => {
  const d = linePath([0, 10, null, 10], { x0: 0, x1: 30, y0: 100, y1: 0, max: 10 });
  assert.equal(d, "M0.0,100.0 L10.0,0.0 M30.0,0.0");
});

test("urgencyOf ranks flagged items by days of cover", () => {
  assert.equal(urgencyOf({ flagged: false, days_of_cover: 2 }), "ok");
  assert.equal(urgencyOf({ flagged: true, days_of_cover: 3 }), "crit");
  assert.equal(urgencyOf({ flagged: true, days_of_cover: 10 }), "high");
  assert.equal(urgencyOf({ flagged: true, days_of_cover: 40 }), "med");
  assert.equal(urgencyOf({ flagged: true, days_of_cover: null }), "med");
});

test("coverText", () => {
  assert.equal(coverText(null), "no sales");
  assert.equal(coverText(4.25), "4.3 days");
});

test("supplierCost rounds the order up to the minimum order", () => {
  assert.deepEqual(supplierCost({ unit_price: 2, min_order: 50 }, 30), { qty: 50, cost: 100 });
  assert.deepEqual(supplierCost({ unit_price: 1.5, min_order: 10 }, 30), { qty: 30, cost: 45 });
});

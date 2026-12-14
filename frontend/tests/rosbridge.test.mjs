import { test } from "node:test";
import assert from "node:assert/strict";
import { RosLink } from "../js/rosbridge.js";

class FakeSocket {
  static last = null;
  constructor(url) { this.url = url; this.sent = []; FakeSocket.last = this; }
  send(data) { this.sent.push(JSON.parse(data)); }
  close() { this.onclose?.(); }
  open() { this.readyState = 1; this.onopen?.(); }
  receive(msg) { this.onmessage?.({ data: JSON.stringify(msg) }); }
}

const make = () => new RosLink("ws://localhost:9090", { WebSocketImpl: FakeSocket, retryMs: 0 });

test("subscribes on open and routes published messages by topic", () => {
  const link = make();
  const got = [];
  link.subscribe("/fleet/state", "warehouse_interfaces/msg/FleetState", (m) => got.push(m));
  link.connect();
  FakeSocket.last.open();
  const sub = FakeSocket.last.sent.find((m) => m.op === "subscribe");
  assert.equal(sub.topic, "/fleet/state");
  assert.equal(sub.type, "warehouse_interfaces/msg/FleetState");
  FakeSocket.last.receive({ op: "publish", topic: "/fleet/state", msg: { estop: true } });
  FakeSocket.last.receive({ op: "publish", topic: "/other", msg: {} });
  assert.deepEqual(got, [{ estop: true }]);
});

test("service calls resolve with the matching response", async () => {
  const link = make();
  link.connect();
  FakeSocket.last.open();
  const p = link.callService("/fleet/set_estop", "warehouse_interfaces/srv/SetEStop", { engaged: true });
  const req = FakeSocket.last.sent.find((m) => m.op === "call_service");
  assert.deepEqual(req.args, { engaged: true });
  FakeSocket.last.receive({ op: "service_response", id: "other", result: true, values: { ok: false } });
  FakeSocket.last.receive({ op: "service_response", id: req.id, result: true, values: { ok: true, message: "ok" } });
  assert.deepEqual(await p, { ok: true, message: "ok" });
});

test("failed service call rejects", async () => {
  const link = make();
  link.connect();
  FakeSocket.last.open();
  const p = link.callService("/x", "t/srv/X", {});
  const req = FakeSocket.last.sent.at(-1);
  FakeSocket.last.receive({ op: "service_response", id: req.id, result: false, values: "service not available" });
  await assert.rejects(p, /service not available/);
});

test("calls while offline reject immediately instead of hanging", async () => {
  const link = make();
  await assert.rejects(link.callService("/x", "t/srv/X", {}), /offline/);
});

test("status callbacks report connect and disconnect, subscriptions resent on reconnect", () => {
  const link = make();
  const statuses = [];
  link.onStatus((s) => statuses.push(s));
  link.subscribe("/fleet/alerts", "warehouse_interfaces/msg/Alert", () => {});
  link.connect();
  FakeSocket.last.open();
  FakeSocket.last.close();
  link.connect();
  FakeSocket.last.open();
  assert.deepEqual(statuses, ["online", "offline", "online"]);
  assert.equal(FakeSocket.last.sent.filter((m) => m.op === "subscribe").length, 1);
});

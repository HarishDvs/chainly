// Minimal rosbridge v2 protocol client: subscribe + call_service over one WebSocket.
//
// Why not roslibjs: this page needs two operations, and speaking the JSON protocol directly
// avoids loading third-party JavaScript from a CDN. The protocol messages used:
//   {op:"subscribe", id, topic, type}           -> server sends {op:"publish", topic, msg}
//   {op:"call_service", id, service, type, args} -> server sends {op:"service_response", id, result, values}

export class RosLink {
  constructor(url, { WebSocketImpl = globalThis.WebSocket, retryMs = 3000 } = {}) {
    this.url = url;
    this.WebSocketImpl = WebSocketImpl;
    this.retryMs = retryMs;
    this.ws = null;
    this.online = false;
    this.subs = new Map();      // topic -> {type, callbacks[]}
    this.pending = new Map();   // call id -> {resolve, reject}
    this.statusCbs = [];
    this.nextId = 1;
    this.retryTimer = null;
  }

  onStatus(cb) { this.statusCbs.push(cb); }

  subscribe(topic, type, cb) {
    const existing = this.subs.get(topic);
    if (existing) { existing.callbacks.push(cb); return; }
    this.subs.set(topic, { type, callbacks: [cb] });
    if (this.online) this._send({ op: "subscribe", id: `sub:${topic}`, topic, type });
  }

  callService(service, type, args) {
    if (!this.online) return Promise.reject(new Error("robots offline (rosbridge not connected)"));
    const id = `call:${this.nextId++}`;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this._send({ op: "call_service", id, service, type, args });
    });
  }

  connect() {
    const ws = new this.WebSocketImpl(this.url);
    this.ws = ws;
    ws.onopen = () => {
      this.online = true;
      for (const [topic, s] of this.subs) this._send({ op: "subscribe", id: `sub:${topic}`, topic, type: s.type });
      this._status("online");
    };
    ws.onmessage = (ev) => this._receive(JSON.parse(ev.data));
    ws.onclose = () => {
      const wasOnline = this.online;
      this.online = false;
      for (const p of this.pending.values()) p.reject(new Error("connection lost"));
      this.pending.clear();
      if (wasOnline) this._status("offline");
      clearTimeout(this.retryTimer);
      if (this.retryMs > 0) this.retryTimer = setTimeout(() => this.connect(), this.retryMs);  // 0: no auto-retry
    };
    ws.onerror = () => {};   // onclose follows and handles the retry
  }

  _receive(m) {
    if (m.op === "publish") {
      const s = this.subs.get(m.topic);
      if (s) for (const cb of s.callbacks) cb(m.msg);
    } else if (m.op === "service_response") {
      const p = this.pending.get(m.id);
      if (!p) return;
      this.pending.delete(m.id);
      if (m.result) p.resolve(m.values);
      else p.reject(new Error(typeof m.values === "string" ? m.values : "service call failed"));
    }
  }

  _send(obj) { this.ws.send(JSON.stringify(obj)); }

  _status(s) { for (const cb of this.statusCbs) cb(s); }
}

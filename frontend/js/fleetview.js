// Pure helpers for the fleet control page (no DOM, no network): unit-tested with node --test.

// Map view: world metres (y up) <-> canvas pixels (y down), aspect ratio kept.
export function makeView(floor, canvasW, canvasH, pad) {
  const scale = Math.min((canvasW - 2 * pad) / floor.width, (canvasH - 2 * pad) / floor.height);
  const toCanvas = (x, y) => ({ x: pad + x * scale, y: pad + (floor.height - y) * scale });
  const toWorld = (px, py) => {
    const x = (px - pad) / scale;
    const y = floor.height - (py - pad) / scale;
    if (x < 0 || y < 0 || x > floor.width || y > floor.height) return null;
    return { x, y };
  };
  return { scale, toCanvas, toWorld };
}

// Same thresholds as fleet_monitor (config/monitor.yaml). The battery is SIMULATED.
export function batteryLevel(pct) {
  if (pct < 0) return "unknown";
  if (pct < 10) return "critical";
  if (pct < 25) return "low";
  return "ok";
}

const STATES = {
  IDLE: { color: "#7aa86e", label: "IDLE" },
  BUSY: { color: "#f0a030", label: "BUSY" },
  CHARGING: { color: "#5fa8d3", label: "CHARGING" },
  PAUSED: { color: "#a08cd8", label: "PAUSED" },
  ESTOP: { color: "#e05252", label: "E-STOP" },
  FAULT: { color: "#d2691e", label: "FAULT" },
  DOWN: { color: "#8a7e6e", label: "DOWN" },
};

export function stateStyle(state) {
  return STATES[state] || { color: "#8a7e6e", label: state };
}

export function reservedAisles(reservations) {
  const out = {};
  for (const r of reservations) {
    const [aisle, robot] = r.split("=");
    if (aisle && robot) out[aisle] = robot;
  }
  return out;
}

export function robotSummary(r) {
  if (!r.task_id) return r.state === "IDLE" ? "idle" : r.state.toLowerCase();
  if (r.waiting_for) return `task ${r.task_id} · waiting for ${r.waiting_for}`;
  return `task ${r.task_id} · ${r.step}`;
}

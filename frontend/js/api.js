// Thin wrapper around the backend REST API (Fetch API).
// The browser only sends intents ("buy a library"); the server computes every number.

const PLAYER_KEY = "udg-tycoon-player-id";
const DEMO_KEY = "udg-tycoon-demo-id"; // demo saves live in this tab only, never replace yours

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export function requestId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID().replaceAll("-", "");
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}

export class Api {
  constructor({ demo = false } = {}) {
    this.store = demo ? sessionStorage : localStorage;
    this.key = demo ? DEMO_KEY : PLAYER_KEY;
    this.playerId = this.store.getItem(this.key);
  }

  setPlayer(id) {
    this.playerId = id;
    this.store.setItem(this.key, id);
  }

  async #request(method, path, body) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (this.playerId) headers["X-Player-Id"] = this.playerId;
    const response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      let message = data.detail ?? `Request failed (${response.status})`;
      if (Array.isArray(message)) message = message.map((d) => d.msg).join(", ");
      throw new ApiError(response.status, message);
    }
    return data;
  }

  catalog() {
    return this.#request("GET", "/api/catalog");
  }

  async createPlayer(universityName) {
    const body = universityName ? { university_name: universityName } : {};
    const state = await this.#request("POST", "/api/players", body);
    this.setPlayer(state.player_id);
    return state;
  }

  state() {
    return this.#request("GET", "/api/game");
  }

  click(count) {
    return this.#request("POST", "/api/game/click", { count });
  }

  purchase(itemId, quantity) {
    return this.#request("POST", "/api/game/purchase", {
      item_id: itemId,
      quantity,
      request_id: requestId(),
    });
  }

  resolveEvent(eventId, choiceId) {
    return this.#request("POST", `/api/game/events/${encodeURIComponent(eventId)}/resolve`, {
      choice_id: choiceId,
      request_id: requestId(),
    });
  }

  leaderboard() {
    return this.#request("GET", "/api/leaderboard");
  }

  // ---------------------------------------------------------------- AI Rector

  rector() {
    return this.#request("GET", "/api/ai");
  }

  setRectorMode(mode) {
    return this.#request("PUT", "/api/ai/mode", { mode });
  }

  decideNow() {
    return this.#request("POST", "/api/ai/decide");
  }

  acceptSuggestion(id) {
    return this.#request("POST", `/api/ai/suggestions/${encodeURIComponent(id)}/accept`);
  }

  // ---------------------------------------------------------------- demo mode

  async createDemo() {
    const state = await this.#request("POST", "/api/demo");
    this.setPlayer(state.player_id);
    return state;
  }

  setSpeed(speed) {
    return this.#request("PUT", "/api/demo/speed", { speed });
  }

  demoSpeed() {
    return this.#request("GET", "/api/demo/speed");
  }

  lastDecision() {
    return this.#request("GET", "/api/ai/last");
  }

  triggerEvent() {
    return this.#request("POST", "/api/demo/event");
  }

  systemStatus() {
    return this.#request("GET", "/api/status");
  }

  // ---------------------------------------------------------------- HPC Lab

  hpcResults() {
    return this.#request("GET", "/api/hpc/results");
  }

  startMiniSim(seeds = 50) {
    return this.#request("POST", "/api/hpc/minisim", { seeds });
  }

  miniSim() {
    return this.#request("GET", "/api/hpc/minisim");
  }

  dismissSuggestion(id) {
    return this.#request("POST", `/api/ai/suggestions/${encodeURIComponent(id)}/dismiss`);
  }
}

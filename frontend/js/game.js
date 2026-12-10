// Game controller: talks to the API, keeps the latest server snapshot and drives the UI.
//
// The server is the source of truth. Between snapshots the browser only *interpolates*
// numbers for smooth display (value + rate * elapsed); every real change goes through the API.

import { Api, ApiError } from "./api.js";
import { HpcLab } from "./hpclab.js";
import { RectorPanel } from "./rector.js";
import * as ui from "./ui.js";
import { World } from "./world.js";

const POLL_MS = 2500;
const CLICK_FLUSH_MS = 300;
const MAX_CLICK_BATCH = 200;

const TAB_INTROS = {
  building: "Build classrooms, offices and bigger facilities. Every milestone (10, 25, 50…) doubles a building's output.",
  faculty: "Faculties cost Knowledge Points and give permanent university-wide bonuses. Each can be upgraded to level 5.",
  staff: "Hire people to produce knowledge and money. Staff can be affected by events.",
  research: "One-time academic and technological breakthroughs. Each branch unlocks step by step.",
  events: "Random university events and how you handled them. Unanswered crises end with the default option.",
  achievements: "Every achievement adds +1% to all production. Climb the career ladder all the way to Emperor.",
  hpc: "The game is a digital twin of a (fictional) university. Here we play thousands of its futures in parallel to compare decision-makers and balance the economy.",
};

const DEMO = new URLSearchParams(location.search).has("demo");
const api = new Api({ demo: DEMO });
const hpcLab = new HpcLab(api);
const game = {
  state: null,
  catalog: null,
  receivedAt: 0,
  serverOffset: 0,
  tab: "building",
  buyMode: "1",
  pendingClicks: 0,
  inflightClicks: 0,
  clickRequest: null,
  leaderboard: null,
  hiddenEventId: null,
  freshTab: true,
  lastError: 0,
  drawerOpen: false,
  inspected: null,
  inspectorSignature: null,
};

let world = null;
let rector = null;

const $ = (sel) => document.querySelector(sel);

// ------------------------------------------------------------------ state handling

function applyState(state, { force = false } = {}) {
  if (!force && game.state && state.server_time < game.state.server_time) return; // stale response
  const previous = game.state;
  game.state = state;
  game.receivedAt = performance.now();
  game.serverOffset = state.server_time - Date.now() / 1000;

  for (const n of state.notifications) ui.toast(n);
  if (previous && state.rank.id !== previous.rank.id) ui.bump(".res-reputation");

  ui.renderHeader(state);
  ui.renderRank(state);
  ui.renderEffects(state);
  world.setState(state);
  $("#events-dot").hidden = !state.pending_event;
  if (game.drawerOpen) renderTab();
  renderInspector();
  renderPendingEvent();
  updateDisplay();
}

/** Interpolated values for display only. */
function view() {
  const s = game.state;
  const dt = game.paused ? 0 : (performance.now() - game.receivedAt) / 1000;
  const r = s.resources;
  const unacknowledged = (game.pendingClicks + game.inflightClicks) * s.click_value;
  let students = r.students;
  if (students < s.capacity) students = Math.min(s.capacity, students + s.rates.attraction * dt);
  return {
    budget: r.budget + s.rates.budget * dt + unacknowledged,
    knowledge: r.knowledge + s.rates.knowledge * dt,
    reputation: r.reputation + s.rates.reputation * dt,
    students,
  };
}

const serverNow = () => Date.now() / 1000 + game.serverOffset;

function updateDisplay() {
  if (!game.state) return;
  const v = view();
  ui.renderResources(v, game.state);
  world.setWallet(v);
  if (game.drawerOpen) ui.refreshAffordability($("#tab-content"), v, game.buyMode);
  if (game.inspected) ui.refreshAffordability($("#inspector"), v, inspectorMode());
  ui.updateEventTimer($("#event-card"), game.state.pending_event, serverNow(), v.budget);
}

// ------------------------------------------------------------------ rendering

function renderTab() {
  const s = game.state;
  const content = $("#tab-content");
  const shopTab = ["building", "faculty", "staff", "research"].includes(game.tab);
  $("#buy-mode").hidden = !shopTab || game.tab === "research";
  $("#tab-intro").textContent = TAB_INTROS[game.tab];

  if (shopTab) {
    // Re-render only when something visible changed; replacing buttons under the
    // cursor every poll would swallow the player's clicks.
    const signature = shopSignature(s);
    if (!game.freshTab && signature === game.shopSignature) {
      ui.refreshAffordability(content, view(), game.buyMode);
      return;
    }
    game.shopSignature = signature;
  } else {
    game.shopSignature = null;
  }
  content.classList.toggle("fresh", game.freshTab);
  game.freshTab = false;

  if (game.tab === "hpc") {
    if (content.dataset.tab !== "hpc") hpcLab.render(content); // static results: render once
    content.dataset.tab = "hpc";
    return;
  }
  content.dataset.tab = game.tab;
  if (shopTab) ui.renderShop(content, game.tab, s, game.catalog, game.tab === "research" ? "1" : game.buyMode);
  else if (game.tab === "events") ui.renderEvents(content, s);
  else ui.renderAchievements(content, s, game.catalog, game.leaderboard);
  ui.applyWidths(content);
  ui.refreshAffordability(content, view(), game.buyMode);
}

function shopSignature(s) {
  const maxMode = game.buyMode === "max";
  const items = s.items
    .filter((i) => i.category === game.tab)
    .map((i) => [i.id, i.level, i.locked_reason, i.next_cost.budget, i.next_milestone,
      i.ten_cost?.budget, i.milestone_cost?.budget,
      Math.round(i.production.budget * 100), Math.round(i.production.knowledge * 100),
      Math.round(i.production.reputation * 100), maxMode ? i.max_affordable : 0]);
  return JSON.stringify([game.tab, game.buyMode, items]);
}

function renderPendingEvent() {
  const event = game.state.pending_event;
  const card = $("#event-card");
  if (event && event.id === game.hiddenEventId) {
    card.hidden = true;
    return;
  }
  ui.renderEventCard(card, event, view().budget);
  ui.updateEventTimer(card, event, serverNow(), view().budget);
}

function openDrawer(tab) {
  closeInspector();
  game.drawerOpen = true;
  $("#drawer").hidden = false;
  switchTab(tab);
}

function closeDrawer() {
  game.drawerOpen = false;
  $("#drawer").hidden = true;
  document.querySelectorAll(".dock-btn").forEach((b) => b.classList.remove("active"));
}

function switchTab(tab) {
  game.tab = tab;
  game.freshTab = true;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tab));
  document.querySelectorAll(".dock-btn").forEach((b) => b.classList.toggle("active", b.dataset.open === tab));
  if (tab === "achievements") loadLeaderboard();
  if (tab === "events" && game.state.pending_event) {
    game.hiddenEventId = null;
    renderPendingEvent();
  }
  renderTab();
}

// ------------------------------------------------------------------ building inspector

const itemInfo = (id) => game.catalog.items.find((i) => i.id === id);
const inspectorMode = () => (itemInfo(game.inspected)?.category === "research" ? "1" : game.buyMode);

function inspect(id) {
  if (!id || !itemInfo(id)) {
    closeInspector();
    return;
  }
  closeDrawer();
  game.inspected = id;
  game.inspectorSignature = null;
  world.select(id);
  $("#inspector").hidden = false;
  renderInspector();
}

function closeInspector() {
  game.inspected = null;
  world?.select(null);
  $("#inspector").hidden = true;
}

function renderInspector() {
  if (!game.inspected) return;
  const st = game.state.items.find((i) => i.id === game.inspected);
  const signature = JSON.stringify([st, game.buyMode]);
  if (signature === game.inspectorSignature) return; // keep buttons stable under the cursor
  game.inspectorSignature = signature;
  ui.renderInspector($("#inspector"), itemInfo(game.inspected), st, game.state.resources, inspectorMode());
  ui.refreshAffordability($("#inspector"), view(), inspectorMode());
}

async function loadLeaderboard() {
  try {
    game.leaderboard = await api.leaderboard();
    if (game.tab === "achievements") renderTab();
  } catch {
    /* the leaderboard is decorative - ignore failures */
  }
}

// ------------------------------------------------------------------ actions

function showError(error) {
  if (error instanceof ApiError && error.status === 409) return; // duplicate/concurrent: just refresh
  ui.toast({ kind: "error", title: "Request denied", message: error.message, icon: "🙅" });
}

function approveDocument(clientX, clientY) {
  if (!game.state) return;
  game.pendingClicks += 1;
  ui.slamStamp();
  ui.bump("#click-btn");
  world.stampClick(`+${ui.money(game.state.click_value)}`, clientX, clientY);
  updateDisplay();
}

async function flushClicks() {
  if (game.clickRequest) return game.clickRequest;
  if (game.pendingClicks === 0) return null;
  const count = Math.min(game.pendingClicks, MAX_CLICK_BATCH);
  game.pendingClicks -= count;
  game.inflightClicks = count;
  game.clickRequest = api.click(count)
    .then((res) => {
      game.inflightClicks = 0;
      applyState(res.state, { force: true });
      if (res.data.rejected > 0) {
        ui.toast({ kind: "error", title: "Slow down!", message: "Too many clicks at once: some were not counted.", icon: "🐌" }, 2500);
      }
    })
    .catch((error) => {
      game.inflightClicks = 0;
      showError(error);
    })
    .finally(() => {
      game.clickRequest = null;
    });
  return game.clickRequest;
}

async function buy(button) {
  const itemId = button.dataset.buy;
  button.classList.add("busy");
  button.disabled = true;
  try {
    await flushClicks(); // make sure the server knows about the money we just clicked
    const raw = button.dataset.quantity ?? "1";
    const quantity = raw === "max" || raw === "milestone" ? raw : Number(raw);
    const res = await api.purchase(itemId, quantity);
    game.inspectorSignature = null;
    applyState(res.state, { force: true });
    ui.bump(".res-budget");
  } catch (error) {
    showError(error);
  } finally {
    button.classList.remove("busy");
  }
}

async function resolveChoice(button) {
  const card = $("#event-card");
  card.querySelectorAll("[data-choice]").forEach((b) => {
    b.disabled = true;
    b.classList.add("busy");
  });
  try {
    await flushClicks();
    const res = await api.resolveEvent(card.dataset.id, button.dataset.choice);
    card.dataset.id = "";
    applyState(res.state, { force: true });
  } catch (error) {
    showError(error);
    card.querySelectorAll("[data-choice]").forEach((b) => b.classList.remove("busy"));
    await refresh();
  }
}

async function refresh() {
  if (game.clickRequest || document.hidden) return;
  try {
    applyState(await api.state());
  } catch (error) {
    if (Date.now() - game.lastError > 15000) {
      game.lastError = Date.now();
      ui.toast({ kind: "error", title: "Connection problem", message: error.message, icon: "📡" });
    }
  }
}

async function newGame() {
  const name = $("#new-name").value.trim();
  if (!confirm("Start a brand new university? Your current one stays on the server, but you will lose access to it from this browser.")) return;
  try {
    const state = await api.createPlayer(name || undefined);
    $("#menu-dialog").close();
    game.hiddenEventId = null;
    game.leaderboard = null;
    applyState(state, { force: true });
  } catch (error) {
    showError(error);
  }
}

// ------------------------------------------------------------------ AI Rector panel

function showRector(open) {
  $("#rector").hidden = !open;
  document.body.classList.toggle("rector-open", open);
  localStorage.setItem("udg-rector-open", open ? "1" : "0");
  if (open) rector.refresh();
}

// ------------------------------------------------------------------ boot

function bindEvents() {
  $("#click-btn").addEventListener("click", () => approveDocument());
  document.querySelectorAll("[data-open]").forEach((btn) => btn.addEventListener("click", () => {
    if (game.drawerOpen && game.tab === btn.dataset.open) closeDrawer();
    else openDrawer(btn.dataset.open);
  }));
  $("#drawer-close").addEventListener("click", closeDrawer);
  $("#career-btn").addEventListener("click", () => openDrawer("achievements"));
  $("#zoom-in").addEventListener("click", () => world.zoomBy(1.25));
  $("#zoom-out").addEventListener("click", () => world.zoomBy(0.8));
  $("#home-btn").addEventListener("click", () => world.home());
  $("#inspector").addEventListener("click", (e) => {
    if (e.target.closest("[data-close]")) return closeInspector();
    const goto = e.target.closest("[data-goto]");
    if (goto) {
      const id = game.inspected;
      openDrawer(goto.dataset.goto);
      const card = $(`#tab-content [data-id="${id}"]`);
      card?.scrollIntoView({ block: "center" });
      card?.classList.add("flash");
      return undefined;
    }
    const btn = e.target.closest("[data-buy]");
    if (btn && !btn.disabled) buy(btn);
    return undefined;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || $("#menu-dialog").open) return;
    if (game.inspected) closeInspector();
    else if (game.drawerOpen) closeDrawer();
  });
  $("#tabs").addEventListener("click", (e) => {
    const tab = e.target.closest(".tab");
    if (tab) switchTab(tab.dataset.tab);
  });
  $("#buy-mode").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-mode]");
    if (!btn) return;
    game.buyMode = btn.dataset.mode;
    document.querySelectorAll("#buy-mode button").forEach((b) => b.classList.toggle("active", b === btn));
    renderTab();
  });
  $("#tab-content").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-buy]");
    if (btn && !btn.disabled) buy(btn);
  });
  $("#event-card").addEventListener("click", (e) => {
    if (e.target.closest("[data-minimize]")) {
      game.hiddenEventId = $("#event-card").dataset.id;
      $("#event-card").hidden = true;
      return;
    }
    const btn = e.target.closest("[data-choice]");
    if (btn && !btn.disabled) resolveChoice(btn);
  });
  $("#rector-btn").addEventListener("click", () => showRector($("#rector").hidden));
  $("#rector-close").addEventListener("click", () => showRector(false));
  $("#menu-btn").addEventListener("click", () => $("#menu-dialog").showModal());
  $("#new-game-btn").addEventListener("click", newGame);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh();
  });
  ui.setupTooltips();
}

// ------------------------------------------------------------------ forum demo mode

async function resetDemo() {
  if (rector.mode !== "off") await api.setRectorMode("off").catch(() => {}); // stop the old save's AI
  const state = await api.createDemo();
  game.hiddenEventId = null;
  rector.seen.clear();
  rector.firstLoad = true;
  rector.signature = null;
  setSpeedButtons(1);
  applyState(state, { force: true });
  rector.refresh();
  world.home();
}

function setSpeedButtons(speed) {
  game.paused = speed === 0;
  document.body.classList.toggle("paused", game.paused);
  document.querySelectorAll("#demo-speed [data-speed]").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.speed) === speed);
  });
}

async function setupDemo() {
  document.body.classList.add("demo");
  $("#demo-bar").hidden = false;
  api.demoSpeed().then((res) => setSpeedButtons(res.speed)).catch(() => {});
  $("#demo-speed").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-speed]");
    if (!btn) return;
    try {
      const res = await api.setSpeed(Number(btn.dataset.speed));
      setSpeedButtons(res.speed);
      if (res.speed === 0) {
        ui.toast({ kind: "rank", title: "Paused", message: "Game time is frozen on the server. Open “how it decided” in the AI panel.", icon: "⏸" }, 3500);
      } else {
        ui.toast({ kind: "rank", title: `Time runs ${res.speed}× faster`, message: "Enforced on the server, demo saves only.", icon: "⏩" }, 2500);
      }
      refresh();
    } catch (error) {
      showError(error);
    }
  });
  $("#demo-event").addEventListener("click", async () => {
    try {
      const res = await api.triggerEvent();
      game.hiddenEventId = null;
      applyState(res.state, { force: true });
    } catch (error) {
      showError(error);
    }
  });
  $("#demo-ai").addEventListener("click", async () => {
    showRector(true);
    await rector.setMode("autopilot");
  });
  $("#demo-reset").addEventListener("click", () => resetDemo().catch(showError));
  try {
    const st = await api.systemStatus();
    const llm = st.ollama.configured ? (st.ollama.reachable ? `🧠 ${st.ollama.model}` : "⚠️ Ollama offline → planner") : "🧮 planner brain";
    $("#demo-status").textContent = `${llm} · 🖥️ ${st.hpc_results.length} HPC result sets`;
    $("#demo-status").title = JSON.stringify(st, null, 1);
  } catch {
    $("#demo-status").textContent = "status unavailable";
  }
}

async function loadOrCreatePlayer() {
  if (DEMO && !api.playerId) return api.createDemo();
  if (api.playerId) {
    try {
      return await api.state();
    } catch (error) {
      if (!(error instanceof ApiError) || ![404, 422].includes(error.status)) throw error;
    }
  }
  return api.createPlayer();
}

async function boot() {
  try {
    game.catalog = await api.catalog();
    const state = await loadOrCreatePlayer();
    // Demo (recording / projector): 30 fps at 1x resolution keeps the GPU free.
    // Override with ?fps=60 or ?dpr=2 in the address bar.
    const params = new URLSearchParams(location.search);
    world = new World($("#world"), {
      maxFps: Number(params.get("fps")) || (DEMO ? 30 : 60),
      maxDpr: Number(params.get("dpr")) || (DEMO ? 1 : 2),
      onMainClick: (x, y) => approveDocument(x, y),
      onPlotClick: (id) => inspect(id),
      onAlertClick: () => {
        game.hiddenEventId = null;
        $("#event-card").dataset.id = "";
        renderPendingEvent();
      },
    });
    world.setCatalog(game.catalog.items);
    rector = new RectorPanel({ api, world, root: $("#rector"), onChanged: () => refresh() });
    bindEvents();
    applyState(state, { force: true });
    const wide = window.innerWidth > 1100;
    showRector(DEMO || localStorage.getItem("udg-rector-open") === "1" || (wide && localStorage.getItem("udg-rector-open") === null));
    rector.refresh();
    if (DEMO) await setupDemo();
    setInterval(flushClicks, CLICK_FLUSH_MS);
    setInterval(refresh, POLL_MS);
    setInterval(() => {
      if (!document.hidden && (!$("#rector").hidden || rector.mode !== "off")) rector.refresh();
    }, POLL_MS);
    setInterval(updateDisplay, 100);
    $("#loading").classList.add("done");
  } catch (error) {
    $("#loading p").textContent = `The university is closed: ${error.message}. Is the server running?`;
  }
}

boot();

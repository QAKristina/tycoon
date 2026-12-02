// Game controller: talks to the API, keeps the latest server snapshot and drives the UI.
//
// The server is the source of truth. Between snapshots the browser only *interpolates*
// numbers for smooth display (value + rate * elapsed); every real change goes through the API.

import { Api, ApiError } from "./api.js";
import * as ui from "./ui.js";

const POLL_MS = 2500;
const CLICK_FLUSH_MS = 300;
const MAX_CLICK_BATCH = 200;

const TAB_INTROS = {
  building: "Build classrooms, offices and increasingly absurd facilities. Every milestone (10, 25, 50…) doubles a building's output.",
  faculty: "Faculties cost Knowledge Points and give permanent university-wide bonuses. Each can be upgraded to level 5.",
  staff: "Hire people to produce knowledge and money. Staff are, regrettably, affected by staff-related disasters.",
  research: "One-time academic and technological breakthroughs. Each branch unlocks step by step.",
  events: "Random university events and how you handled them. Ignored crises resolve themselves - usually badly.",
  achievements: "Every achievement adds +1% to all production. Climb the career ladder all the way to Emperor.",
};

const api = new Api();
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
};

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
  renderTab();
  renderPendingEvent();
  updateDisplay();
}

/** Interpolated values for display only. */
function view() {
  const s = game.state;
  const dt = (performance.now() - game.receivedAt) / 1000;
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
  ui.refreshAffordability($("#tab-content"), v, game.buyMode);
  ui.updateEventTimer($("#event-card"), game.state.pending_event, serverNow(), v.budget);
}

// ------------------------------------------------------------------ rendering

function renderTab() {
  const s = game.state;
  const content = $("#tab-content");
  const shopTab = ["building", "faculty", "staff", "research"].includes(game.tab);
  $("#buy-mode").hidden = !shopTab || game.tab === "research";
  $("#tab-intro").textContent = TAB_INTROS[game.tab];
  $("#events-dot").hidden = !s.pending_event;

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

function switchTab(tab) {
  game.tab = tab;
  game.freshTab = true;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tab));
  if (tab === "achievements") loadLeaderboard();
  if (tab === "events" && game.state.pending_event) {
    game.hiddenEventId = null;
    renderPendingEvent();
  }
  renderTab();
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

function onDocumentClick(event) {
  if (!game.state) return;
  game.pendingClicks += 1;
  ui.slamStamp();
  const x = event.clientX || $("#click-btn").getBoundingClientRect().left + 90;
  const y = event.clientY || $("#click-btn").getBoundingClientRect().top + 60;
  ui.floater(`+${ui.money(game.state.click_value)}`, x, y);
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
        ui.toast({ kind: "error", title: "Slow down!", message: "Even bureaucracy has limits. Some documents bounced back.", icon: "🐌" }, 2500);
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
    const quantity = game.buyMode === "max" && game.tab !== "research" ? "max" : 1;
    const res = await api.purchase(itemId, quantity);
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

// ------------------------------------------------------------------ boot

function bindEvents() {
  $("#click-btn").addEventListener("click", onDocumentClick);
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
  $("#menu-btn").addEventListener("click", () => $("#menu-dialog").showModal());
  $("#new-game-btn").addEventListener("click", newGame);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh();
  });
  ui.setupTooltips();
}

async function loadOrCreatePlayer() {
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
    bindEvents();
    applyState(state, { force: true });
    setInterval(flushClicks, CLICK_FLUSH_MS);
    setInterval(refresh, POLL_MS);
    setInterval(updateDisplay, 100);
    $("#loading").classList.add("done");
  } catch (error) {
    $("#loading p").textContent = `The university is closed: ${error.message}. Is the server running?`;
  }
}

boot();

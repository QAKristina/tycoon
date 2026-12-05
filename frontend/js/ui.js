// Rendering helpers. Pure "state in, DOM out" functions - no game logic lives here.

const $ = (sel, root = document) => root.querySelector(sel);

// ------------------------------------------------------------------ formatting

const SUFFIXES = ["", "K", "M", "B", "T", "Qa", "Qi", "Sx"];

export function fmt(value, decimals = 1) {
  if (!Number.isFinite(value)) return "0";
  const abs = Math.abs(value);
  if (abs < 1000) {
    if (abs < 10 && !Number.isInteger(value)) return value.toFixed(decimals === 0 ? 0 : 2);
    if (abs < 100 && !Number.isInteger(value)) return value.toFixed(decimals);
    return Math.floor(value).toString();
  }
  const tier = Math.min(SUFFIXES.length - 1, Math.floor(Math.log10(abs) / 3));
  const scaled = value / 10 ** (tier * 3);
  return `${scaled.toFixed(scaled < 10 ? 2 : scaled < 100 ? 1 : 0)}${SUFFIXES[tier]}`;
}

export const money = (v) => `€${fmt(v)}`;
export const rate = (v) => `${v >= 0 ? "+" : ""}${fmt(v)}/s`;

export function duration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

export function ago(serverNow, timestamp) {
  const s = serverNow - timestamp;
  if (s < 5) return "just now";
  return `${duration(s)} ago`;
}

export function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

/** CSP forbids inline style attributes, so bar widths are applied through the CSSOM. */
export function applyWidths(root) {
  root.querySelectorAll("[data-w]").forEach((el) => {
    el.style.width = `${Math.max(0, Math.min(100, Number(el.dataset.w)))}%`;
  });
}

const bar = (pct, cls = "") => `<div class="bar ${cls}"><i data-w="${(pct * 100).toFixed(1)}"></i></div>`;

// ------------------------------------------------------------------ header / sidebar

export function renderResources(view, state) {
  $("#res-budget").textContent = money(view.budget);
  $("#res-knowledge").textContent = `${fmt(view.knowledge)} KP`;
  $("#res-reputation").textContent = fmt(view.reputation);
  $("#res-students").textContent = fmt(Math.floor(view.students), 0);
  $("#rate-budget").textContent = rate(state.rates.budget);
  $("#rate-knowledge").textContent = rate(state.rates.knowledge);
  $("#rate-reputation").textContent = rate(state.rates.reputation);
  const full = view.students >= state.capacity - 0.01;
  const mood = state.balance_profile === "balance_v2" ? ` · 😊 ${Math.round(state.happiness * 100)}%` : "";
  $("#rate-students").textContent = full
    ? `${fmt(state.capacity, 0)} seats · FULL${mood}`
    : `${fmt(state.capacity, 0)} seats · ${rate(state.rates.attraction)}${mood}`;
}

export function renderHeader(state) {
  $("#university-name").textContent = state.university_name;
  document.title = `${state.university_name} · University Tycoon`;
  $("#rank-badge").textContent = state.rank.title;
  $("#click-value").textContent = `+${money(state.click_value)}`;
  $("#docs-count").textContent = fmt(state.stats.total_clicks, 0);
}

export function renderRank(state) {
  const r = state.rank;
  $("#rank-title").textContent = r.title;
  $("#rank-motto").textContent = r.motto;
  $("#rank-step").textContent = `${r.index + 1} / ${r.total}`;
  const box = $("#rank-next");
  if (!r.next_title) {
    box.innerHTML = `<p class="top-rank">👑 You have reached the top. The empire is complete.</p>`;
    return;
  }
  const s = state.resources.students;
  const rep = state.resources.reputation;
  box.innerHTML = `
    <div class="next-rank-name">Next promotion: <b>${esc(r.next_title)}</b></div>
    <div class="req">
      <div class="req-label">🎒 Students <b>${fmt(Math.floor(s), 0)} / ${fmt(r.next_students, 0)}</b></div>
      ${bar(Math.min(1, s / r.next_students), "students")}
    </div>
    <div class="req">
      <div class="req-label">⭐ Reputation <b>${fmt(rep)} / ${fmt(r.next_reputation, 0)}</b></div>
      ${bar(Math.min(1, rep / r.next_reputation), "reputation")}
    </div>`;
  applyWidths(box);
}

function describeModifier(m) {
  const pct = Math.round((m.factor - 1) * 100);
  const target = {
    all: "all production", click: "click power", budget: "budget", knowledge: "knowledge",
    reputation: "reputation", attraction: "student attraction", "tag:lab": "computer labs",
    "tag:staff": "staff output", "tag:ai": "AI output",
  }[m.target] ?? m.target;
  if (m.factor === 0) return { text: `${target} stopped`, good: false };
  return { text: `${pct > 0 ? "+" : ""}${pct}% ${target}`, good: pct > 0 };
}

export function renderEffects(state) {
  const panel = $("#effects-panel");
  panel.hidden = state.modifiers.length === 0;
  $("#effects").innerHTML = state.modifiers.map((m) => {
    const d = describeModifier(m);
    return `<li><span>${esc(m.label)}</span><span class="${d.good ? "good" : "bad"}">${esc(d.text)}</span>
      <small>${duration(m.remaining)}</small></li>`;
  }).join("");
}

// ------------------------------------------------------------------ shop

const CHIP_LIMIT = 4;

function productionChip(prod) {
  const parts = [];
  if (prod.budget) parts.push(`${money(prod.budget)}/s`);
  if (prod.knowledge) parts.push(`${fmt(prod.knowledge)} KP/s`);
  if (prod.reputation) parts.push(`${fmt(prod.reputation)} rep/s`);
  return parts.length ? `<span class="chip prod" data-tip="Current total output of everything of this type you own.">Producing ${parts.join(" · ")}</span>` : "";
}

const MILESTONES = [0, 10, 25, 50, 100, 150, 200, 300, 400];

/** "Lvl 23 -> 25: x2" with a progress bar from the previous milestone (display only). */
function milestoneLine(st) {
  if (!st.next_milestone || !st.level) return "";
  const prev = Math.max(...MILESTONES.filter((m) => m <= st.level));
  const pct = (st.level - prev) / Math.max(1, st.next_milestone - prev);
  return `<div class="milestone-line" data-tip="At level ${st.next_milestone} this item's output doubles.">
    <span>Lvl ${st.level} → ${st.next_milestone}: <b>×2</b></span>${bar(pct, "milestone")}</div>`;
}

/** Price and button label for the selected buy mode; all prices come from the server. */
export function purchaseFor(info, st, buyMode) {
  if (!st.level || info.category === "research") {
    const label = info.category === "research" ? "Research" : info.category === "faculty"
      ? "Open" : info.category === "staff" ? "Hire" : "Build";
    return { quantity: 1, cost: st.next_cost, label };
  }
  if (buyMode === "10" && st.ten_cost) return { quantity: 10, cost: st.ten_cost, label: "Lvl +10" };
  if (buyMode === "milestone" && st.milestone_cost) {
    return { quantity: "milestone", cost: st.milestone_cost, label: `→ Lvl ${st.next_milestone}` };
  }
  if (buyMode === "max") {
    return { quantity: "max", cost: st.next_cost, label: st.max_affordable > 0 ? `Max (+${st.max_affordable})` : "Max" };
  }
  return { quantity: 1, cost: st.next_cost, label: "Lvl +1" };
}

function ownedLine(info, st) {
  if (info.category === "research") return st.level > 0 ? "✅ <b>Researched</b>" : "Not researched";
  if (info.max_level && info.max_level <= 10) {
    const stars = Array.from({ length: info.max_level }, (_, i) =>
      i < st.level ? "★" : `<span class="off">★</span>`).join("");
    return `<span class="stars">${stars}</span> Level <b>${st.level}</b> / ${info.max_level}`;
  }
  if (info.max_level) return `Lvl <b>${st.level}</b> / ${info.max_level}`;
  if (!st.level) return info.category === "staff" ? "Not hired yet" : "Not built yet";
  return `Lvl <b>${st.level}</b>`;
}

function priceHtml(cost, wallet) {
  const shortB = cost.budget > wallet.budget ? "short" : "";
  const shortK = cost.knowledge > wallet.knowledge ? "short" : "";
  return `<div class="price"><span class="${shortB}" data-price="budget">${money(cost.budget)}</span>${
    cost.knowledge ? `<span class="kp ${shortK}" data-price="knowledge">${fmt(cost.knowledge)} KP</span>` : ""}</div>`;
}

export function itemCard(info, st, wallet, buyMode, extra = "") {
  const maxed = st.max_level !== null && st.level >= st.max_level;
  const locked = !st.unlocked;
  const classes = ["card", locked ? "locked" : "", maxed ? "maxed" : ""].join(" ");
  const chips = info.effects.slice(0, CHIP_LIMIT).map((e) => `<span class="chip">${esc(e)}</span>`);
  const produces = info.effects.some((e) => e.endsWith("/s"));
  if (st.next_milestone && produces && !st.level && info.category !== "faculty" && info.category !== "research") {
    chips.push(`<span class="chip milestone" data-tip="Every milestone doubles the output of this item.">x2 output at Lvl ${st.next_milestone}</span>`);
  }
  if (st.upkeep) chips.push(`<span class="chip upkeep" data-tip="Staff upkeep: salaries paid every second.">Upkeep ${money(st.upkeep)}/s</span>`);
  let foot;
  if (maxed) {
    foot = `<span class="lock-reason">✔ Maximum level reached</span>`;
  } else if (locked) {
    foot = `<span class="lock-reason">🔒 ${esc(st.locked_reason)}</span>`;
  } else {
    const p = purchaseFor(info, st, buyMode);
    foot = `${priceHtml(p.cost, wallet)}
      <button type="button" class="btn buy" data-buy="${esc(info.id)}" data-quantity="${p.quantity}"
        data-cost-budget="${p.cost.budget}" data-cost-knowledge="${p.cost.knowledge}"
        data-max="${p.quantity === "max" ? st.max_affordable : 0}">${esc(p.label)}</button>`;
  }
  return `<article class="${classes}" data-id="${esc(info.id)}">
    <div class="card-top">
      <div class="card-icon">${esc(info.icon)}</div>
      <div><div class="card-title">${esc(info.name)}</div><div class="card-owned">${ownedLine(info, st)}</div></div>
    </div>${milestoneLine(st)}
    <p class="card-desc">${esc(info.description)}</p>
    <div class="chips">${chips.join("")}${st.level ? productionChip(st.production) : ""}</div>
    <div class="card-foot">${foot}</div>${extra}
  </article>`;
}

export function renderShop(container, category, state, catalog, buyMode) {
  const byId = new Map(state.items.map((i) => [i.id, i]));
  const infos = catalog.items.filter((i) => i.category === category);
  if (category !== "research") {
    container.innerHTML = `<div class="grid">${infos
      .map((info) => itemCard(info, byId.get(info.id), state.resources, buyMode)).join("")}</div>`;
    return;
  }
  const branches = new Map(state.research_branches.map((b) => [b.name, b]));
  const groups = Map.groupBy ? Map.groupBy(infos, (i) => i.branch) : groupBy(infos, (i) => i.branch);
  container.innerHTML = [...groups.entries()].map(([branch, items]) => {
    const b = branches.get(branch) ?? { completed: 0, total: items.length };
    return `<h3 class="section-title">${esc(branch)} <small>${b.completed} / ${b.total} researched</small></h3>
      <div class="grid">${items.map((info) => itemCard(info, byId.get(info.id), state.resources, buyMode)).join("")}</div>`;
  }).join("");
}

function groupBy(list, keyFn) {
  const map = new Map();
  for (const item of list) {
    const key = keyFn(item);
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(item);
  }
  return map;
}

const CATEGORY_LABEL = { building: "Campus", staff: "Staff", faculty: "Faculties", research: "Research" };

/** The pop-up shown when a building is clicked on the campus map. */
export function renderInspector(container, info, st, wallet, buyMode) {
  const tools = `<div class="insp-tools"><button type="button" class="insp-link" data-goto="${esc(info.category)}">
    See all ${CATEGORY_LABEL[info.category] ?? ""} →</button></div>`;
  container.innerHTML = `<button type="button" class="insp-close" data-close aria-label="Close">✕</button>${
    itemCard(info, st, wallet, buyMode, tools)}`;
}

/** Cheap per-frame update: highlight what is affordable with the interpolated wallet. */
export function refreshAffordability(container, view, buyMode) {
  container.querySelectorAll("[data-buy]").forEach((btn) => {
    const okB = view.budget + 1e-6 >= Number(btn.dataset.costBudget);
    const okK = view.knowledge + 1e-6 >= Number(btn.dataset.costKnowledge);
    const ok = btn.dataset.quantity === "max" ? Number(btn.dataset.max) > 0 || (okB && okK) : okB && okK;
    if (!btn.classList.contains("busy")) btn.disabled = !ok;
    const card = btn.closest(".card");
    card.classList.toggle("can-buy", ok);
    card.querySelector('[data-price="budget"]')?.classList.toggle("short", !okB);
    card.querySelector('[data-price="knowledge"]')?.classList.toggle("short", !okK);
  });
}

// ------------------------------------------------------------------ events tab

const STATUS_LABEL = { pending: "Awaiting decision", resolved: "Handled", expired: "Ignored", instant: "Happened" };

export function renderEvents(container, state) {
  const forecast = `<div class="forecast">
      <div class="stat-box"><div class="label">Next crisis expected in</div><div class="value">~${duration(state.next_event_in)}</div></div>
      <div class="stat-box"><div class="label">Crises handled personally</div><div class="value">${state.stats.events_resolved}</div></div>
      <div class="stat-box"><div class="label">Active effects</div><div class="value">${state.modifiers.length}</div></div>
    </div>`;
  if (!state.events.length) {
    container.innerHTML = `${forecast}<p class="empty">Suspiciously quiet. Nothing has gone wrong yet… yet.</p>`;
    return;
  }
  container.innerHTML = `${forecast}<div class="event-list">${state.events.map((e) => {
    const choice = e.choices.find((c) => c.id === e.chosen);
    return `<article class="event-item">
      <div class="ev-icon">${esc(e.icon)}</div>
      <div>
        <h3>${esc(e.title)} <span class="status ${e.status}">${STATUS_LABEL[e.status]}</span>
          <span class="when">${ago(state.server_time, e.created_at)}</span></h3>
        <p>${esc(e.description)}</p>
        ${choice ? `<p>Response: <b>${esc(choice.label)}</b></p>` : ""}
        ${e.outcome ? `<p class="outcome">→ ${esc(e.outcome)}</p>` : ""}
      </div>
    </article>`;
  }).join("")}</div>`;
}

// ------------------------------------------------------------------ achievements tab

export function renderAchievements(container, state, catalog, leaderboard) {
  const unlocked = state.achievements;
  const count = Object.keys(unlocked).length;
  const cards = catalog.achievements.map((a) => `
    <div class="ach ${unlocked[a.id] ? "unlocked" : ""}" data-tip="${esc(a.description)}">
      <div class="ach-icon">${esc(a.icon)}</div>
      <div><b>${esc(a.title)}</b><small>${esc(a.description)}</small></div>
    </div>`).join("");
  const ladder = catalog.ranks.map((r, i) => {
    const cls = i < state.rank.index ? "done" : i === state.rank.index ? "current done" : "";
    const req = i === 0 ? "Where it all begins" : `${fmt(r.students, 0)} students · ${fmt(r.reputation, 0)} reputation`;
    const perk = i === 0 ? "" : `+${Math.round(r.production_bonus * 100)}% production · x${r.click_multiplier} clicks`;
    return `<div class="ladder-step ${cls}"><div class="num">${i + 1}</div>
      <div><b>${esc(r.title)}</b><br><small>${esc(req)}</small></div><small>${esc(perk)}</small></div>`;
  }).join("");
  const rows = (leaderboard ?? []).map((e, i) => `
    <tr class="${e.university_name === state.university_name ? "me" : ""}"><td>${i + 1}</td><td>${esc(e.university_name)}</td>
    <td>${esc(catalog.ranks.find((r) => r.id === e.rank)?.title ?? e.rank)}</td><td>${fmt(e.students, 0)}</td></tr>`).join("");
  container.innerHTML = `
    <h3 class="section-title">Achievements <small>${count} / ${catalog.achievements.length} unlocked · +${count}% to all production</small></h3>
    <div class="ach-grid">${cards}</div>
    <h3 class="section-title">Career ladder</h3>
    <div class="ladder">${ladder}</div>
    <h3 class="section-title">Hall of Fame <small>universities on this server</small></h3>
    <table class="leaderboard"><thead><tr><th>#</th><th>University</th><th>Rank</th><th>Students</th></tr></thead>
    <tbody>${rows || `<tr><td colspan="4" class="muted">Loading…</td></tr>`}</tbody></table>`;
}

// ------------------------------------------------------------------ pending event card

export function renderEventCard(card, event, budget) {
  if (!event) {
    card.hidden = true;
    card.dataset.id = "";
    return;
  }
  if (card.dataset.id === event.id && !card.hidden) return; // already showing
  card.dataset.id = event.id;
  card.hidden = false;
  card.innerHTML = `
    <button class="min-btn" type="button" data-minimize title="Decide later">✕</button>
    <div class="crisis-label">⚠ UNIVERSITY CRISIS</div>
    <h3><span>${esc(event.icon)}</span>${esc(event.title)}</h3>
    <p>${esc(event.description)}</p>
    <div class="choices">${event.choices.map((c) => `
      <button type="button" class="btn choice" data-choice="${esc(c.id)}" data-cost="${c.cost.budget}"
        ${c.cost.budget > budget ? "disabled" : ""}>
        <span class="choice-label"><span>${esc(c.label)}</span>${c.cost.budget ? `<span class="cost">${money(c.cost.budget)}</span>` : `<span class="cost">Free</span>`}</span>
        <span class="choice-desc">${esc(c.description)}</span>
      </button>`).join("")}</div>
    <div class="timer"><div class="bar"><i data-timer></i></div><small data-timer-text></small></div>`;
}

export function updateEventTimer(card, event, serverNow, budget) {
  if (card.hidden || !event?.expires_at) return;
  const total = event.expires_at - event.created_at;
  const left = Math.max(0, event.expires_at - serverNow);
  const bar = card.querySelector("[data-timer]");
  if (bar) bar.style.width = `${(left / total) * 100}%`;
  const text = card.querySelector("[data-timer-text]");
  if (text) text.textContent = left > 0 ? `If ignored, the default response happens in ${duration(left)}.` : "Time is up…";
  card.querySelectorAll("[data-choice]").forEach((btn) => {
    if (!btn.classList.contains("busy")) btn.disabled = Number(btn.dataset.cost) > budget;
  });
}

// ------------------------------------------------------------------ feedback

export function toast({ kind = "info", title, message, icon = "📣" }, ttl = 5200) {
  const box = $("#toasts");
  // At 10x/100x the game produces many notifications: never stack duplicates.
  if ([...box.children].some((c) => c.dataset.title === title)) return;
  const el = document.createElement("div");
  el.dataset.title = title;
  el.className = `toast ${kind}`;
  el.innerHTML = `<div class="t-icon">${esc(icon)}</div><div><b>${esc(title)}</b><span>${esc(message)}</span></div>`;
  box.prepend(el);
  while (box.children.length > 4) box.lastElementChild.remove();
  setTimeout(() => {
    el.classList.add("out");
    setTimeout(() => el.remove(), 400);
  }, kind === "rank" ? ttl * 1.6 : ttl);
}

export function floater(text, x, y, color) {
  const layer = $("#floaters");
  const rect = layer.getBoundingClientRect();
  const el = document.createElement("div");
  el.className = "floater";
  el.textContent = text;
  el.style.left = `${x - rect.left + (Math.random() * 30 - 15)}px`;
  el.style.top = `${y - rect.top - 10}px`;
  if (color) el.style.color = color;
  layer.append(el);
  setTimeout(() => el.remove(), 1000);
}

export function slamStamp() {
  const stamp = $("#stamp");
  stamp.classList.remove("slam");
  void stamp.offsetWidth; // restart the CSS animation
  stamp.classList.add("slam");
}

export function bump(selector) {
  const el = $(selector);
  if (!el) return;
  el.classList.remove("bump");
  void el.offsetWidth;
  el.classList.add("bump");
}

export function setupTooltips() {
  const tip = $("#tooltip");
  document.addEventListener("mouseover", (e) => {
    const target = e.target.closest?.("[data-tip]");
    if (!target) {
      tip.hidden = true;
      return;
    }
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    const r = target.getBoundingClientRect();
    const top = r.bottom + 8 + tip.offsetHeight > innerHeight ? r.top - tip.offsetHeight - 8 : r.bottom + 8;
    tip.style.top = `${top}px`;
    tip.style.left = `${Math.min(innerWidth - tip.offsetWidth - 10, Math.max(10, r.left))}px`;
  });
}

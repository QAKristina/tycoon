// HPC Lab tab: committed experiment results + a live mini-simulation, drawn as plain SVG.
// (No chart library: the Content-Security-Policy allows scripts from this site only.)

import { esc } from "./ui.js";

const RANKS = [["dean", "Dean"], ["vice_rector", "Vice-Rector"], ["rector", "Rector"]];
const NAMES = {
  random: "🎲 Random",
  "greedy-cheapest": "🛒 Greedy (cheapest)",
  "coffee-first": "☕ Coffee first",
  "research-rush": "🔬 Research rush",
  "rollout-planner": "🤖 AI planner",
  "milestone-chaser": "★ Milestone chaser",
  "llm-rector": "🧠 LLM Rector",
};
const COLORS = {
  random: "#9aa3b5", "greedy-cheapest": "#3d8bf0", "coffee-first": "#a0642d",
  "research-rush": "#1aa3b3", "rollout-planner": "#8f5be0", "llm-rector": "#e0569b",
  "milestone-chaser": "#d99a00",
};

// ------------------------------------------------------------------ charts

/** Horizontal box plots: p10-p90 whiskers, quartile box, median line. Lower is better. */
function boxPlot(strategies, rank) {
  const rows = Object.entries(strategies)
    .map(([name, s]) => [name, s.ranks[rank]])
    .filter(([, r]) => r && r.minutes.n > 0)
    .sort((a, b) => a[1].minutes.median - b[1].minutes.median);
  if (!rows.length) return `<p class="muted">Nobody reached this rank.</p>`;
  const W = 520, rowH = 34, left = 160, right = 20, top = 8, H = top + rows.length * rowH + 28;
  const max = Math.max(...rows.map(([, r]) => r.minutes.p90)) * 1.08;
  const min = Math.min(...rows.map(([, r]) => r.minutes.p10)) * 0.9;
  const x = (v) => left + ((v - min) / (max - min)) * (W - left - right);
  const ticks = niceTicks(min, max, 5);
  let svg = `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Minutes to ${rank}">`;
  for (const t of ticks) {
    svg += `<line x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${H - 22}" class="grid"/>`;
    svg += `<text x="${x(t)}" y="${H - 6}" class="tick" text-anchor="middle">${t}</text>`;
  }
  rows.forEach(([name, r], i) => {
    const m = r.minutes, y = top + i * rowH + rowH / 2, c = COLORS[name] ?? "#888";
    svg += `<text x="${left - 8}" y="${y + 4}" class="label" text-anchor="end">${esc(NAMES[name] ?? name)}</text>`;
    svg += `<line x1="${x(m.p10)}" x2="${x(m.p90)}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="2"/>`;
    svg += `<rect x="${x(m.q1)}" y="${y - 10}" width="${Math.max(2, x(m.q3) - x(m.q1))}" height="20" rx="5" fill="${c}" fill-opacity="0.35" stroke="${c}" stroke-width="2"/>`;
    svg += `<line x1="${x(m.median)}" x2="${x(m.median)}" y1="${y - 12}" y2="${y + 12}" stroke="${c}" stroke-width="4"/>`;
    svg += `<text x="${x(m.p90) + 6}" y="${y + 4}" class="value">${Math.round(m.median)}′</text>`;
  });
  return `${svg}</svg>`;
}

/** Grouped bars: median minutes to Rector before / after a balance change. */
function beforeAfter(sets) {
  const names = Object.keys(sets);
  const bots = Object.keys(sets[names[0]].strategies);
  const W = 520, left = 160, top = 6, rowH = 44, H = top + bots.length * rowH + 22;
  const val = (set, bot) => sets[set].strategies[bot]?.ranks.rector.minutes.median ?? 0;
  const max = Math.max(...names.flatMap((n) => bots.map((b) => val(n, b)))) * 1.15;
  const x = (v) => left + (v / max) * (W - left - 20);
  let svg = `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Balance before and after">`;
  bots.forEach((bot, i) => {
    const y = top + i * rowH;
    svg += `<text x="${left - 8}" y="${y + 24}" class="label" text-anchor="end">${esc(NAMES[bot] ?? bot)}</text>`;
    names.forEach((set, j) => {
      const v = val(set, bot), yy = y + 4 + j * 18;
      svg += `<rect x="${left}" y="${yy}" width="${x(v) - left}" height="15" rx="4" class="${j === 0 ? "bar-before" : "bar-after"}"/>`;
      svg += `<text x="${x(v) + 5}" y="${yy + 12}" class="value">${Math.round(v)}′</text>`;
    });
  });
  return `${svg}</svg>`;
}

/** Speed-up vs workers, with the ideal (linear) line for comparison. */
function scalingChart(rows) {
  const W = 520, H = 230, left = 44, bottom = 34, top = 10, right = 16;
  const maxW = Math.max(...rows.map((r) => r.workers));
  const maxS = Math.max(maxW, ...rows.map((r) => r.speedup));
  const x = (w) => left + ((w - 1) / Math.max(1, maxW - 1)) * (W - left - right);
  const y = (s) => H - bottom - ((s - 0) / maxS) * (H - top - bottom);
  let svg = `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Speed-up versus workers">`;
  for (const t of niceTicks(0, maxS, 4)) {
    svg += `<line x1="${left}" x2="${W - right}" y1="${y(t)}" y2="${y(t)}" class="grid"/>`;
    svg += `<text x="${left - 6}" y="${y(t) + 4}" class="tick" text-anchor="end">${t}×</text>`;
  }
  for (const r of rows) svg += `<text x="${x(r.workers)}" y="${H - 14}" class="tick" text-anchor="middle">${r.workers}</text>`;
  svg += `<text x="${(W + left) / 2}" y="${H - 1}" class="tick" text-anchor="middle">workers (CPU processes)</text>`;
  svg += `<line x1="${x(1)}" y1="${y(1)}" x2="${x(maxW)}" y2="${y(maxW)}" class="ideal"/>`;
  svg += `<text x="${x(maxW) - 4}" y="${y(maxW) + 14}" class="tick" text-anchor="end">ideal</text>`;
  svg += `<polyline points="${rows.map((r) => `${x(r.workers)},${y(r.speedup)}`).join(" ")}" class="measured"/>`;
  for (const r of rows) {
    svg += `<circle cx="${x(r.workers)}" cy="${y(r.speedup)}" r="5" class="dot"/>`;
    svg += `<text x="${x(r.workers)}" y="${y(r.speedup) - 10}" class="value" text-anchor="middle">${r.speedup}×</text>`;
  }
  return `${svg}</svg>`;
}

function niceTicks(min, max, n) {
  const step0 = (max - min) / n;
  const mag = 10 ** Math.floor(Math.log10(step0 || 1));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? step0;
  const out = [];
  for (let t = Math.ceil(min / step) * step; t <= max; t += step) out.push(Math.round(t * 100) / 100);
  return out;
}

function envLine(env, extra = "") {
  if (!env) return "";
  const where = env.measured_on === "slurm-cluster" ? `SLURM cluster, ${env.nodes} node(s)` : "this laptop (not a cluster)";
  return `<p class="env">Measured on ${esc(where)} · ${esc(env.processor)} · ${env.cpu_count} logical CPUs · ${env.workers} workers · commit ${esc(env.git_commit)}${extra}</p>`;
}

// ------------------------------------------------------------------ the tab

export class HpcLab {
  constructor(api) {
    this.api = api;
    this.data = null;
    this.rank = "rector";
    this.mini = null;
    this.timer = null;
  }

  async render(container) {
    this.container = container;
    if (!this.data) {
      container.innerHTML = `<p class="muted">Loading the HPC results…</p>`;
      try {
        this.data = await this.api.hpcResults();
      } catch (error) {
        container.innerHTML = `<p class="muted">HPC results unavailable: ${esc(error.message)}</p>`;
        return;
      }
    }
    this.#draw();
  }

  #draw() {
    const d = this.data, c = this.container;
    if (!c?.isConnected || c.dataset.tab !== "hpc") return; // the player switched tabs
    const rc = d.rector_comparison, bs = d.balance_sweep, sc = d.scaling;
    const runs = (rc?.runs ?? 0) + (bs?.runs ?? 0) + (d.economy_v1_v2?.runs ?? 0);
    const rankBtns = RANKS.map(([id, label]) =>
      `<button type="button" data-rank="${id}" class="${id === this.rank ? "active" : ""}">${label}</button>`).join("");
    let html = `<div class="lab-hero">🖥️ We played <b>${runs.toLocaleString()}</b> university futures in parallel —
      same rules as the game, different decision-makers.</div>`;

    if (rc) {
      html += `<section class="lab-card"><h3>Who is the better Rector?</h3>
        <p class="lab-sub">Game-minutes needed to reach a rank (lower is better). Box = middle 50% of the
        ${rc.seeds_per_strategy} seeds, line = median, whiskers = 10–90%.</p>
        <div class="seg small" data-ranks>${rankBtns}</div>
        ${boxPlot(rc.strategies, this.rank)}
        <p class="lab-take">${this.#takeaway(rc.strategies)}</p>${this.#llmLine(d.llm_rector)}
        ${envLine(rc.environment, ` · ${rc.wall_seconds} s wall time`)}</section>`;
    }
    html += this.#miniCard();
    const eco = d.economy_v1_v2;
    if (eco) {
      const sets = Object.fromEntries(Object.entries(eco.profiles).map(([k, v]) => [k, v]));
      const v2 = eco.profiles.balance_v2.checks;
      const ok = (flag) => (flag ? "✅" : "⚠️");
      html += `<section class="lab-card"><h3>Economy v1 vs v2 (levels)</h3>
        <p class="lab-sub">Median minutes to Rector on the old economy (v1) and the new level economy
        (v2): ${eco.seeds.bots} seeds per bot, ${eco.seeds["rollout-planner"]} for the planner.</p>
        <p class="legend"><i class="bar-before"></i>balance_v1 <i class="bar-after"></i>balance_v2</p>
        ${beforeAfter(sets)}
        <p class="lab-take">${ok(v2.dead_zone.ok)} longest dead zone ${v2.dead_zone.longest_minutes} min ·
          ${ok(v2.dominance.ok)} fastest bot ${Math.round(v2.dominance.advantage_vs_planner * 100)}% faster than the planner ·
          ${ok(v2.pacing.rector.sensible_in_target)} Rector in 60–90 min</p>
        ${envLine(eco.environment, ` · ${eco.runs.toLocaleString()} games in ${eco.wall_seconds} s`)}</section>`;
    }
    if (bs) {
      const [before, after] = Object.keys(bs.sets);
      html += `<section class="lab-card"><h3>Balancing the economy</h3>
        <p class="lab-sub">Median minutes to Rector. The sweep showed a long Vice-Rector → Rector plateau;
        making the International Campus cheaper (€1.5M → €900k) shortens it.</p>
        <p class="legend"><i class="bar-before"></i>${esc(before)} <i class="bar-after"></i>${esc(after)}</p>
        ${beforeAfter(bs.sets)}${envLine(bs.environment)}</section>`;
    }
    if (sc) {
      const best = sc.strong_scaling.reduce((a, b) => (b.speedup > a.speedup ? b : a));
      html += `<section class="lab-card"><h3>Does it scale?</h3>
        <p class="lab-sub">Same ${sc.strong_scaling[0].runs} games, more CPU workers (strong scaling).</p>
        ${scalingChart(sc.strong_scaling)}
        <p class="lab-take">${best.workers} workers finish the batch <b>${best.speedup}× faster</b>
          (${best.game_hours_per_second} game-hours per second). A cluster adds nodes the same way.</p>
        ${envLine(sc.environment)}<p class="env">${esc(sc.note ?? "")}</p></section>`;
    }
    c.innerHTML = html;
    c.onclick = (e) => this.#click(e);
    this.#widths();
  }

  #takeaway(strategies) {
    const rows = Object.entries(strategies)
      .filter(([, s]) => s.ranks[this.rank]?.minutes.n)
      .sort((a, b) => a[1].ranks[this.rank].minutes.median - b[1].ranks[this.rank].minutes.median);
    if (!rows.length) return "";
    const [name, s] = rows[0];
    const label = RANKS.find(([id]) => id === this.rank)[1];
    return `Fastest to ${label}: <b>${esc(NAMES[name] ?? name)}</b> (median ${Math.round(s.ranks[this.rank].minutes.median)} min).`;
  }

  #llmLine(llm) {
    const s = llm?.strategies?.["llm-rector"];
    if (!s) return "";
    const decisions = s.runs * 60;
    return `<p class="lab-take">🧠 LLM Rector (${esc(llm.model)}): median <b>${(s.decision_ms.median / 1000).toFixed(1)} s</b>
      per decision, ${s.fallbacks} of ~${decisions} decisions fell back to the planner. Small sample: ${s.runs} games.</p>`;
  }

  #miniCard() {
    const m = this.mini;
    let body = `<p class="lab-sub">Play 200 more university futures right now on this laptop's CPU cores.</p>
      <button type="button" class="btn buy" data-minisim ${m && !m.finished ? "disabled" : ""}>▶ Run a mini-simulation</button>`;
    if (m && m.total) {
      const pct = Math.round((100 * m.done) / m.total);
      body += `<div class="progress"><i data-pct="${pct}"></i></div>
        <p class="lab-take">${m.done} / ${m.total} games · ${m.workers} workers · ${m.wall_seconds} s ·
        ${m.game_hours} game-hours simulated${m.finished ? " ✔" : "…"}</p>`;
      if (m.strategies && Object.keys(m.strategies).length) body += boxPlot(m.strategies, this.rank);
      if (m.error) body += `<p class="lab-take">⚠️ ${esc(m.error)}</p>`;
    }
    return `<section class="lab-card live"><h3>Live: run it yourself</h3>${body}</section>`;
  }

  async #click(e) {
    const rank = e.target.closest("[data-rank]");
    if (rank) {
      this.rank = rank.dataset.rank;
      this.#draw();
      this.#widths();
      return;
    }
    if (e.target.closest("[data-minisim]")) {
      this.container.dataset.tab = "hpc";
      this.mini = await this.api.startMiniSim().catch((err) => ({ error: err.message }));
      this.#draw();
      this.#poll();
    }
  }

  #poll() {
    clearTimeout(this.timer);
    this.timer = setTimeout(async () => {
      try {
        this.mini = await this.api.miniSim();
      } catch {
        return;
      }
      this.#draw();
      this.#widths();
      if (!this.mini.finished) this.#poll();
    }, 700);
  }

  /** Progress bar width via the CSSOM (inline style attributes are blocked by the CSP). */
  #widths() {
    this.container?.querySelectorAll("[data-pct]").forEach((el) => {
      el.style.width = `${el.dataset.pct}%`;
    });
  }
}

// AI Rector panel: mode switch (Human / Advisor / Autopilot), active brain and the Rector's Diary.
//
// The browser never decides anything here: it shows what the server-side AI decided and,
// in Advisor mode, sends the human's "accept" back. The engine executes every action.

import { esc, toast } from "./ui.js";

const STATUS_ICON = {
  applied: "✅",
  accepted: "👍",
  suggested: "💡",
  dismissed: "🙅",
  failed: "⛔",
  saving: "🐷",
};

const KIND_ICON = { unlock: "🏗️", hire: "👩‍🏫", upgrade: "⬆️", resolve_event: "📢", wait: "⏳" };

export class RectorPanel {
  constructor({ api, world, root, onChanged }) {
    this.api = api;
    this.world = world;
    this.root = root;
    this.onChanged = onChanged; // called when the AI changed the game (refresh the state)
    this.status = null;
    this.seen = new Set();
    this.firstLoad = true;
    this.$ = (sel) => root.querySelector(sel);
    root.addEventListener("click", (e) => this.#click(e));
  }

  get mode() {
    return this.status?.mode ?? "off";
  }

  async refresh() {
    try {
      this.render(await this.api.rector());
    } catch {
      /* the panel is optional - the game keeps working without it */
    }
  }

  async setMode(mode) {
    try {
      this.render(await this.api.setRectorMode(mode));
      const text = {
        off: ["Human in charge", "The AI Rector has gone back to its coffee.", "🧑"],
        advisor: ["Advisor mode", "The AI Rector will suggest moves. You click Accept.", "💡"],
        autopilot: ["Autopilot engaged", "The AI Rector now runs the university by itself.", "🚀"],
      }[mode];
      toast({ kind: "rank", title: text[0], message: text[1], icon: text[2] }, 3500);
      setTimeout(() => this.refresh(), 1500);
    } catch (error) {
      toast({ kind: "error", title: "AI Rector unavailable", message: error.message, icon: "🤖" });
    }
  }

  render(status) {
    this.status = status;
    this.root.querySelectorAll("[data-ai-mode]").forEach((b) => {
      b.classList.toggle("active", b.dataset.aiMode === status.mode);
    });
    document.body.classList.toggle("ai-on", status.mode !== "off");
    document.body.classList.toggle("ai-autopilot", status.mode === "autopilot");

    const brain = this.$("#rector-brain");
    const llm = status.provider !== "planner";
    brain.textContent = !status.online
      ? "⚠️ offline brain · planner"
      : `${llm ? "🧠" : "🧮"} ${status.provider} · ${status.model}`;
    brain.classList.toggle("offline", !status.online);
    brain.title = status.offline_reason || "Which brain makes the decisions";
    this.$("#rector-thinking").hidden = !(status.thinking && status.mode !== "off");

    const signature = JSON.stringify([status.suggestion?.id, status.diary.map((d) => [d.id, d.status])]);
    if (signature === this.signature) return; // nothing new: keep the DOM as it is
    this.signature = signature;
    this.#renderSuggestion(status.suggestion);
    this.#renderDiary(status.diary);
    this.#announce(status.diary);
  }

  #renderSuggestion(s) {
    const box = this.$("#rector-suggestion");
    box.hidden = !s;
    if (!s) return;
    box.innerHTML = `
      <div class="sg-title">💡 The Rector suggests: <b>${esc(s.action_label)}</b></div>
      <p class="sg-reason">“${esc(s.reasoning)}”</p>
      <p class="sg-effect">${esc(s.expected_effect)}</p>
      <div class="sg-actions">
        <button type="button" class="btn buy" data-accept="${esc(s.id)}">Accept ✔</button>
        <button type="button" class="btn" data-dismiss="${esc(s.id)}">Not now</button>
      </div>`;
    if (s.target) this.world.highlight(s.target, "💡 Suggested");
  }

  #renderDiary(diary) {
    const list = this.$("#rector-diary");
    if (!diary.length) {
      list.innerHTML = `<li class="empty">No decisions yet. Switch on Advisor or Autopilot and the
        Rector starts writing.</li>`;
      return;
    }
    list.innerHTML = diary.map((d) => {
      const kind = d.action_id.split(":")[0];
      const brain = d.fallback_reason ? `planner (fallback: ${esc(d.fallback_reason)})` : `${esc(d.provider)} · ${esc(d.model)}`;
      return `<li class="entry ${esc(d.status)}${this.seen.has(d.id) ? "" : " new"}">
        <div class="entry-head"><span class="kind">${KIND_ICON[kind] ?? "🤖"}</span>
          <b>${esc(d.action_label)}</b><span class="st" title="${esc(d.status)}">${STATUS_ICON[d.status] ?? ""}</span></div>
        <p class="reason">${esc(d.reasoning)}</p>
        <p class="meta">${brain} · ${Math.round(d.latency_ms)} ms${d.status === "failed" && d.result ? ` · ${esc(d.result)}` : ""}</p>
      </li>`;
    }).join("");
  }

  /** Highlight what the AI just did on the map and refresh the game state. */
  #announce(diary) {
    let changed = false;
    for (const d of [...diary].reverse()) {
      if (this.seen.has(d.id)) continue;
      this.seen.add(d.id);
      if (this.firstLoad) continue;
      if (d.status === "applied" || d.status === "accepted") {
        changed = true;
        if (d.target) this.world.highlight(d.target, "🤖 AI Rector");
      }
    }
    this.firstLoad = false;
    if (changed) this.onChanged();
  }

  /** "How it decided": the observation the AI saw and the answer it gave (latest decision). */
  async explain() {
    const dialog = document.getElementById("explain-dialog");
    const body = document.getElementById("explain-body");
    let last = {};
    try {
      last = await this.api.lastDecision();
    } catch {
      /* shown as "no decision yet" below */
    }
    if (!last.observation) {
      body.innerHTML = `<h2>How the AI Rector decided</h2><p class="muted">No decision since the server started.
        Switch on Advisor or Autopilot, or press “think now”, then open this again.</p>`;
      dialog.showModal();
      return;
    }
    const o = last.observation;
    const r = o.resources;
    const num = (v) => (v === undefined || v === null ? "–" : Number(v).toLocaleString("en", { maximumFractionDigits: 1 }));
    const cost = (c) => (c ? [c.budget ? `€${num(c.budget)}` : "", c.kp ? `${num(c.kp)} KP` : ""].filter(Boolean).join(" + ") : "free");
    const rows = o.legal_actions.map((a) => {
      const p = a.projected_10min || {};
      const chosen = a.id === last.action_id;
      const extra = [a.reaches_milestone ? "★ milestone" : "", a.time_to_afford_s ? `save up ~${a.time_to_afford_s}s` : ""].filter(Boolean).join(" · ");
      return `<tr class="${chosen ? "chosen" : ""}"><td>${chosen ? "✅ " : ""}${esc(a.what)}<small>${esc(a.id)}${extra ? ` · ${esc(extra)}` : ""}</small></td>
        <td class="n">${esc(cost(a.cost))}</td><td class="n">${p.score ?? 0}</td><td class="n">${p.kp_pct ? `${p.kp_pct > 0 ? "+" : ""}${p.kp_pct}%` : "–"}</td></tr>`;
    }).join("");
    const brain = last.fallback_reason ? `planner (fallback: ${esc(last.fallback_reason)})` : `${esc(last.provider)} · ${esc(last.model)}`;
    body.innerHTML = `
      <h2>How the AI Rector decided</h2>
      <div class="explain-grid">
        <section>
          <h3>1 · What it saw <small>(observation v${o.observation_version}, built by the server)</small></h3>
          <p class="facts"><b>${esc(o.rank.current)}</b> → ${esc(o.rank.next ?? "top rank")} (${o.rank.progress_pct}%) ·
            €${num(r.budget)} · ${num(r.kp)} KP · ${num(r.students)}/${num(r.student_capacity)} students · 😊 ${Math.round(r.happiness * 100)}%</p>
          ${o.pending_choice ? `<p class="facts crisis">Crisis: ${esc(o.pending_choice.title)}</p>` : ""}
          <h3>2 · Legal moves, scored by simulation <small>(10 game-minutes ahead)</small></h3>
          <table><thead><tr><th>Move</th><th class="n">Cost</th><th class="n">Score</th><th class="n">KP/s</th></tr></thead><tbody>${rows}</tbody></table>
        </section>
        <section class="answer">
          <h3>3 · What the model answered</h3>
          <p class="quote">“${esc(last.reasoning)}”</p>
          <p>${esc(last.expected_effect)}</p>
          <p class="muted">${brain} · ${Math.round(last.latency_ms)} ms · ${esc(last.status)}</p>
          <h3>4 · Guardrails</h3>
          <p class="muted">The answer had to be one of the listed moves, valid JSON and kind text; the engine then applied it through the same checks as a human click.</p>
        </section>
      </div>
      <details><summary>Raw JSON the model received</summary><pre>${esc(JSON.stringify(o, null, 1))}</pre></details>`;
    dialog.showModal();
  }

  async #click(e) {
    const mode = e.target.closest("[data-ai-mode]");
    if (mode) return this.setMode(mode.dataset.aiMode);
    const accept = e.target.closest("[data-accept]");
    if (accept) {
      accept.disabled = true;
      try {
        await this.api.acceptSuggestion(accept.dataset.accept);
        this.onChanged();
      } catch (error) {
        toast({ kind: "error", title: "Too late", message: error.message, icon: "⌛" });
      }
      return this.refresh();
    }
    const dismiss = e.target.closest("[data-dismiss]");
    if (dismiss) {
      await this.api.dismissSuggestion(dismiss.dataset.dismiss).catch(() => {});
      return this.refresh();
    }
    if (e.target.closest("[data-ai-explain]")) return this.explain();
    if (e.target.closest("[data-ai-now]")) {
      await this.api.decideNow().catch(() => {});
      setTimeout(() => this.refresh(), 1200);
    }
    return undefined;
  }
}

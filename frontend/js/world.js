// The campus world: an isometric, hand-drawn (canvas) view of the player's university.
//
// Purely presentational. It reads the latest server snapshot and draws what the player
// owns; clicks are reported back to the controller through callbacks. No game rules here.

const TW = 64; // tile width in world pixels
const TH = 32; // tile height
const BLOCK = 6; // tiles per city block
const STEP = BLOCK + 1; // block + avenue
const COLS = 5;
const ROWS = 4;
const MAP_W = COLS * STEP + 3;
const MAP_H = ROWS * STEP + 3;
const AVE = (i) => 2 + i * STEP; // avenue line coordinate

/** Projects tile coordinates (x, y) and height z to world pixels. */
const iso = (x, y, z = 0) => [(x - y) * (TW / 2), (x + y) * (TH / 2) - z];

// ----------------------------------------------------------------------------- random

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ----------------------------------------------------------------------------- colours

function shade(hex, amount) {
  const n = parseInt(hex.slice(1), 16);
  const f = (c) => Math.max(0, Math.min(255, Math.round(c + (amount < 0 ? c : 255 - c) * amount)));
  return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
}

// ----------------------------------------------------------------------------- layout

const BUILDING_STYLE = {
  main_hall: { w: 5, d: 4, h: 64, wall: "#efe2c6", roof: "#3f8f88", kind: "hall", sign: "🏛️" },
  small_classroom: { w: 3, d: 3, h: 26, wall: "#c75a3f", roof: "#5c4b51", kind: "gable", sign: "🏫" },
  admin_office: { w: 3, d: 3, h: 30, wall: "#d9c49a", roof: "#8a7a62", kind: "flat", sign: "🗂️" },
  coffee_machine: { w: 1, d: 1, h: 16, wall: "#7a4a2c", roof: "#e94f4f", kind: "kiosk", sign: "☕" },
  library: { w: 5, d: 4, h: 40, wall: "#d8c6a6", roof: "#30507a", kind: "hall", sign: "📚" },
  exam_factory: { w: 5, d: 4, h: 34, wall: "#9aa1a8", roof: "#6c737b", kind: "factory", sign: "📝" },
  computer_lab: { w: 4, d: 4, h: 38, wall: "#7fb3d8", roof: "#4c6f8c", kind: "glass", sign: "💻" },
  lecture_hall: { w: 5, d: 5, h: 42, wall: "#bf5b45", roof: "#3f8f88", kind: "hall", sign: "🏛️" },
  auto_grading: { w: 4, d: 4, h: 32, wall: "#b7bec7", roof: "#59626d", kind: "robot", sign: "🤖" },
  international_campus: { w: 5, d: 5, h: 58, wall: "#f2f0ea", roof: "#3a6ea5", kind: "tower", sign: "🌍" },
  ai_research_center: { w: 4, d: 4, h: 84, wall: "#27354d", roof: "#1b2536", kind: "ai", sign: "🧠" },
  rectors_office: { w: 5, d: 5, h: 54, wall: "#f0dcb0", roof: "#c99a2e", kind: "palace", sign: "👑" },
  mega_dome: { w: 6, d: 6, h: 30, wall: "#d7dde5", roof: "#9fd3f0", kind: "dome", sign: "🏟️" },
  fist: { w: 5, d: 4, h: 34, wall: "#4f79c2", roof: "#28467f", kind: "faculty", sign: "💾" },
  economics: { w: 5, d: 4, h: 34, wall: "#3f9a6b", roof: "#24603f", kind: "faculty", sign: "📈" },
  applied_sciences: { w: 5, d: 4, h: 34, wall: "#d88c3a", roof: "#8f5314", kind: "faculty", sign: "🔬" },
  arts: { w: 5, d: 4, h: 34, wall: "#b25fa8", roof: "#6d2f68", kind: "faculty", sign: "🎨" },
  international_relations: { w: 5, d: 4, h: 34, wall: "#3aa6b6", roof: "#1f6873", kind: "faculty", sign: "🤝" },
};

// Which block (column, row) each plot uses, and an offset inside the 6x6 block.
const PLOTS = [
  ["fist", 0, 0], ["international_campus", 1, 0], ["ai_research_center", 2, 0],
  ["rectors_office", 3, 0], ["economics", 4, 0],
  ["exam_factory", 0, 1], ["library", 1, 1], ["main_hall", 2, 1],
  ["lecture_hall", 3, 1], ["applied_sciences", 4, 1],
  ["computer_lab", 0, 2], ["small_classroom", 1, 2, 0, 0], ["admin_office", 1, 2, 3, 3],
  ["coffee_machine", 2, 2, 0, 4], ["auto_grading", 3, 2], ["arts", 4, 2],
  ["international_relations", 1, 3], ["mega_dome", 2, 3],
];
const PLAZA = [2, 2];
const PARKS = [[0, 3, "pond"], [3, 3, "field"], [4, 3, "garden"]];

const MILESTONES = [10, 25, 50, 100, 150, 200, 300, 400];

const SKIN = ["#f1c9a5", "#e0ac83", "#c98d63", "#a96e4a", "#7d5234", "#f5d7bd"];
const SHIRT = ["#e55353", "#3f7fd8", "#f2b33d", "#45b07a", "#9a5fd0", "#ef7fb0", "#2fb3c4", "#ffffff"];
const STAFF_LOOK = {
  teaching_assistant: "#7fc6ff", lecturer: "#3a4b6b", secretary: "#d0569b", professor: "#20232b",
  it_admin: "#2e7d32", erasmus_coordinator: "#1f5fbf", vice_dean: "#7a1f2b", ai_professor: "#9aa7b8",
};

// ----------------------------------------------------------------------------- world

export class World {
  constructor(canvas, { onPlotClick, onMainClick, onAlertClick, maxFps = 60, maxDpr = 2 }) {
    this.canvas = canvas;
    // alpha:false lets the browser skip blending the canvas with the page: cheaper frames.
    this.ctx = canvas.getContext("2d", { alpha: false });
    // Frame and resolution caps: a demo recorded on a laptop shares the GPU with the
    // screen recorder (and maybe a local language model), so it draws less often.
    this.frameMs = 1000 / Math.max(10, maxFps);
    this.maxDpr = maxDpr;
    this.callbacks = { onPlotClick, onMainClick, onAlertClick };
    this.state = null;
    this.catalog = new Map();
    this.wallet = { budget: 0, knowledge: 0 };
    this.cam = { x: 0, y: 0, zoom: 1 };
    this.hover = null;
    this.selected = null;
    this.pulse = new Map(); // plot id -> time of last "built" animation
    this.aiMarks = new Map(); // plot id -> {t, text}: what the AI Rector just did
    this.squash = 0;
    this.floaters = [];
    this.particles = [];
    this.walkers = [];
    this.lastIncome = 0;
    this.time = 0;
    this.plots = this.#buildPlots();
    this.#buildScenery();
    this.#bindInput();
    this.#resize();
    new ResizeObserver(() => this.#resize()).observe(canvas);
    this.home();
    requestAnimationFrame((t) => this.#frame(t));
  }

  // ---------------------------------------------------------------- public API

  setCatalog(items) {
    this.catalog = new Map(items.map((i) => [i.id, i]));
  }

  setState(state) {
    const prev = this.state;
    this.state = state;
    if (prev) {
      for (const item of state.items) {
        const before = prev.items.find((i) => i.id === item.id);
        if (before && item.level > before.level) this.celebrate(item.id, item.level - before.level);
      }
    }
    this.#syncWalkers();
  }

  setWallet(wallet) {
    this.wallet = wallet;
  }

  centerOn(id, zoom) {
    const plot = this.plots.get(id);
    if (!plot) return;
    const [cx, cy] = iso(plot.x + plot.w / 2, plot.y + plot.d / 2, 20);
    if (zoom) this.cam.zoom = zoom;
    this.cam.x = cx;
    this.cam.y = cy + 40;
  }

  /** The starting view: main hall and plaza in the middle of the screen. */
  home() {
    const [x, y] = iso(AVE(2) + 3.5, AVE(1) + 5.5);
    this.cam.x = x;
    this.cam.y = y;
    this.#setZoom(this.view.w < 700 ? 0.75 : 1);
  }

  zoomBy(factor) {
    this.#setZoom(this.cam.zoom * factor);
  }

  select(id) {
    this.selected = id;
  }

  /** Visual feedback for a click on the administration building. */
  stampClick(text, clientX, clientY) {
    this.squash = 1;
    const hall = this.plots.get("main_hall");
    let pos;
    if (clientX !== undefined) pos = this.#toWorld(clientX, clientY);
    else pos = iso(hall.x + hall.w / 2, hall.y + hall.d / 2, hall.style.h + 40);
    this.floaters.push({ x: pos[0] + (Math.random() * 30 - 15), y: pos[1] - 10, text, color: "#ffe066", t: 0, big: true });
    for (let i = 0; i < 4; i += 1) {
      this.particles.push({
        x: pos[0], y: pos[1], vx: (Math.random() - 0.5) * 160, vy: -120 - Math.random() * 120,
        rot: Math.random() * 6, vr: (Math.random() - 0.5) * 10, t: 0,
      });
    }
  }

  /** Pulse a plot the AI Rector acted on (or suggests), with a small caption. */
  highlight(id, text = "🤖 AI Rector", { follow = false } = {}) {
    if (!this.plots.has(id)) return;
    this.aiMarks.set(id, { t: this.time, text });
    if (follow) this.centerOn(id);
  }

  celebrate(id, amount) {
    const plot = this.plots.get(id);
    if (!plot) return;
    this.pulse.set(id, this.time);
    const [x, y] = iso(plot.x + plot.w / 2, plot.y + plot.d / 2, this.#height(plot) + 30);
    this.floaters.push({ x, y, text: amount > 1 ? `+${amount} built!` : "Built!", color: "#7dffb0", t: 0, big: true });
    for (let i = 0; i < 14; i += 1) {
      this.particles.push({
        x, y: y + 20, vx: (Math.random() - 0.5) * 220, vy: -160 - Math.random() * 140,
        rot: Math.random() * 6, vr: (Math.random() - 0.5) * 12, t: 0, confetti: SHIRT[i % SHIRT.length],
      });
    }
  }

  // ---------------------------------------------------------------- layout

  #buildPlots() {
    const plots = new Map();
    for (const [id, bx, by, ox, oy] of PLOTS) {
      const style = BUILDING_STYLE[id];
      const x0 = AVE(bx) + 1;
      const y0 = AVE(by) + 1;
      const x = ox ?? Math.floor((BLOCK - style.w) / 2);
      const y = oy ?? Math.floor((BLOCK - style.d) / 2);
      plots.set(id, { id, style, bx, by, x: x0 + x, y: y0 + y, w: style.w, d: style.d });
    }
    return plots;
  }

  #buildScenery() {
    const rand = mulberry32(2024);
    const blocked = new Set();
    const mark = (x, y) => blocked.add(`${x},${y}`);
    for (const p of this.plots.values()) {
      for (let x = p.x - 1; x <= p.x + p.w; x += 1) for (let y = p.y - 1; y <= p.y + p.d; y += 1) mark(x, y);
    }
    const [px, py] = PLAZA;
    for (let x = 0; x < BLOCK; x += 1) for (let y = 0; y < BLOCK; y += 1) mark(AVE(px) + 1 + x, AVE(py) + 1 + y);
    this.parks = PARKS.map(([bx, by, kind]) => {
      for (let x = 0; x < BLOCK; x += 1) for (let y = 0; y < BLOCK; y += 1) {
        if (kind !== "garden" || (x > 0 && x < 5 && y > 0 && y < 5)) mark(AVE(bx) + 1 + x, AVE(by) + 1 + y);
      }
      return { bx, by, kind, x: AVE(bx) + 1, y: AVE(by) + 1 };
    });

    this.isPath = (x, y) => {
      const onX = (x - 2) % STEP === 0 && x >= 2 && x <= AVE(COLS);
      const onY = (y - 2) % STEP === 0 && y >= 2 && y <= AVE(ROWS);
      const inX = x >= 2 && x <= AVE(COLS);
      const inY = y >= 2 && y <= AVE(ROWS);
      return (onX && inY) || (onY && inX);
    };

    this.trees = [];
    for (let x = -2; x < MAP_W + 1; x += 1) {
      for (let y = -2; y < MAP_H + 1; y += 1) {
        if (this.isPath(x, y) || blocked.has(`${x},${y}`)) continue;
        const border = x < 2 || y < 2 || x > AVE(COLS) || y > AVE(ROWS);
        if (rand() < (border ? 0.55 : 0.32)) {
          const r = rand();
          this.trees.push({
            x: x + 0.2 + rand() * 0.6, y: y + 0.2 + rand() * 0.6,
            kind: r < 0.22 ? "pine" : "round",
            color: r > 0.86 ? "#e2783a" : r > 0.78 ? "#d9b13b" : ["#4caf50", "#3d9a48", "#5cbf5a", "#2f8a4c"][Math.floor(rand() * 4)],
            size: 0.8 + rand() * 0.45,
          });
        }
      }
    }
    // Street furniture along the avenues.
    this.props = [];
    for (let i = 0; i <= COLS; i += 1) {
      for (let y = 4; y < AVE(ROWS); y += 4) this.props.push({ kind: "lamp", x: AVE(i) + 0.9, y: y + 0.5 });
    }
    for (let j = 0; j <= ROWS; j += 1) {
      for (let x = 5; x < AVE(COLS); x += 5) this.props.push({ kind: "bench", x: x + 0.5, y: AVE(j) + 0.95 });
    }
    this.flowers = [];
    for (let k = 0; k < 400; k += 1) {
      const x = rand() * MAP_W;
      const y = rand() * MAP_H;
      if (this.isPath(Math.floor(x), Math.floor(y)) || blocked.has(`${Math.floor(x)},${Math.floor(y)}`)) continue;
      this.flowers.push({ x, y, c: ["#fff3a6", "#ff9fb3", "#ffffff", "#b4d6ff"][k % 4], tuft: k % 3 === 0 });
    }
  }

  // ---------------------------------------------------------------- input

  #bindInput() {
    const c = this.canvas;
    const pointers = new Map();
    let drag = null;
    let pinch = null;

    c.addEventListener("pointerdown", (e) => {
      c.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pointers.size === 1) drag = { x: e.clientX, y: e.clientY, cx: this.cam.x, cy: this.cam.y, moved: false };
      if (pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y), zoom: this.cam.zoom };
        drag = null;
      }
    });
    c.addEventListener("pointermove", (e) => {
      if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        this.#setZoom(pinch.zoom * (Math.hypot(a.x - b.x, a.y - b.y) / pinch.dist));
        return;
      }
      if (drag && pointers.size === 1) {
        const dx = e.clientX - drag.x;
        const dy = e.clientY - drag.y;
        if (Math.hypot(dx, dy) > 6) drag.moved = true;
        if (drag.moved) {
          this.cam.x = drag.cx - dx / this.cam.zoom;
          this.cam.y = drag.cy - dy / this.cam.zoom;
          this.#clampCamera();
          c.classList.add("dragging");
        }
        return;
      }
      this.hover = this.#pick(e.clientX, e.clientY);
      c.classList.toggle("pointer", Boolean(this.hover));
    });
    const end = (e) => {
      pointers.delete(e.pointerId);
      c.classList.remove("dragging");
      if (pointers.size < 2) pinch = null;
      if (drag && !drag.moved && e.type === "pointerup") this.#handleClick(e);
      if (pointers.size === 0) drag = null;
    };
    c.addEventListener("pointerup", end);
    c.addEventListener("pointercancel", end);
    c.addEventListener("pointerleave", () => {
      this.hover = null;
    });
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      const before = this.#toWorld(e.clientX, e.clientY);
      this.#setZoom(this.cam.zoom * Math.exp(-e.deltaY * 0.0015));
      const after = this.#toWorld(e.clientX, e.clientY);
      this.cam.x += before[0] - after[0];
      this.cam.y += before[1] - after[1];
      this.#clampCamera();
    }, { passive: false });
  }

  #handleClick(e) {
    const hit = this.#pick(e.clientX, e.clientY);
    if (hit === "alert") this.callbacks.onAlertClick();
    else if (hit === "main_hall") this.callbacks.onMainClick(e.clientX, e.clientY);
    else if (hit) this.callbacks.onPlotClick(hit);
    else this.callbacks.onPlotClick(null);
  }

  #setZoom(z) {
    const min = Math.max(0.35, Math.min(this.view.w / 2600, this.view.h / 1500));
    this.cam.zoom = Math.max(min, Math.min(2.2, z));
    this.#clampCamera();
  }

  #clampCamera() {
    const [left] = iso(0, MAP_H);
    const [right] = iso(MAP_W, 0);
    const [, bottom] = iso(MAP_W, MAP_H);
    this.cam.x = Math.max(left + 100, Math.min(right - 100, this.cam.x));
    this.cam.y = Math.max(120, Math.min(bottom - 120, this.cam.y));
  }

  #resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, this.maxDpr);
    const rect = this.canvas.getBoundingClientRect();
    this.view = { w: rect.width, h: rect.height, dpr, left: rect.left, top: rect.top };
    this.canvas.width = Math.round(rect.width * dpr);
    this.canvas.height = Math.round(rect.height * dpr);
  }

  #toWorld(clientX, clientY) {
    const { w, h, left, top } = this.view;
    return [
      (clientX - left - w / 2) / this.cam.zoom + this.cam.x,
      (clientY - top - h / 2) / this.cam.zoom + this.cam.y,
    ];
  }

  #pick(clientX, clientY) {
    if (!this.state) return null;
    const [wx, wy] = this.#toWorld(clientX, clientY);
    if (this.alertPos && Math.hypot(wx - this.alertPos[0], wy - this.alertPos[1]) < 26) return "alert";
    const sorted = [...this.plots.values()].sort((a, b) => (b.x + b.w + b.y + b.d) - (a.x + a.w + a.y + a.d));
    for (const p of sorted) {
      const owned = this.#level(p.id) > 0 || p.id === "main_hall";
      const h = owned ? this.#height(p) + (p.style.kind === "dome" ? 60 : 30) : 34;
      const poly = [iso(p.x, p.y, h), iso(p.x + p.w, p.y, h), iso(p.x + p.w, p.y, 0),
        iso(p.x + p.w, p.y + p.d, 0), iso(p.x, p.y + p.d, 0), iso(p.x, p.y + p.d, h)];
      if (pointInPolygon(wx, wy, poly)) return p.id;
    }
    return null;
  }

  // ---------------------------------------------------------------- state helpers

  #item(id) {
    return this.state?.items.find((i) => i.id === id);
  }

  #level(id) {
    return this.#item(id)?.level ?? 0;
  }

  #tier(plot) {
    const level = this.#level(plot.id);
    if (plot.style.kind === "faculty") return Math.max(0, level - 1);
    return MILESTONES.filter((m) => level >= m).length;
  }

  #height(plot) {
    if (plot.id === "main_hall") return plot.style.h + (this.state ? this.state.rank.index * 6 : 0);
    const tier = this.#tier(plot);
    const step = plot.style.kind === "faculty" ? 10 : plot.style.h * 0.28;
    return plot.style.h + Math.min(tier, 6) * step;
  }

  #syncWalkers() {
    const s = this.state;
    const students = Math.floor(s.resources.students);
    const wantStudents = Math.min(70, Math.max(2, Math.round(2 + Math.sqrt(students) * 1.4)));
    const wantStaff = s.items.filter((i) => i.category === "staff" && i.level > 0)
      .flatMap((i) => Array.from({ length: Math.min(3, 1 + Math.floor(Math.log10(i.level + 1) * 1.5)) }, () => i.id));
    const kept = this.walkers.filter((w) => !w.staff).slice(0, wantStudents);
    while (kept.length < wantStudents) kept.push(this.#spawnWalker());
    const staff = wantStaff.map((id, i) => {
      const existing = this.walkers.find((w) => w.staff === id && w.slot === i);
      return existing ?? { ...this.#spawnWalker(), staff: id, slot: i };
    });
    this.walkers = [...kept, ...staff];
  }

  #spawnWalker() {
    const r = Math.random;
    const horizontal = r() < 0.5;
    const line = AVE(Math.floor(r() * ((horizontal ? ROWS : COLS) + 1)));
    const along = 2 + r() * ((horizontal ? COLS : ROWS) * STEP);
    const lane = 0.25 + r() * 0.5;
    return {
      x: horizontal ? along : line + lane,
      y: horizontal ? line + lane : along,
      dir: horizontal ? (r() < 0.5 ? [1, 0] : [-1, 0]) : r() < 0.5 ? [0, 1] : [0, -1],
      lane,
      speed: 0.55 + r() * 0.45,
      skin: SKIN[Math.floor(r() * SKIN.length)],
      shirt: SHIRT[Math.floor(r() * SHIRT.length)],
      phase: r() * 10,
      pause: 0,
    };
  }

  #moveWalkers(dt) {
    const maxX = AVE(COLS);
    const maxY = AVE(ROWS);
    for (const w of this.walkers) {
      if (w.pause > 0) {
        w.pause -= dt;
        continue;
      }
      const nx = w.x + w.dir[0] * w.speed * dt;
      const ny = w.y + w.dir[1] * w.speed * dt;
      // Crossing an intersection centre? Maybe turn.
      const cx = w.dir[0] ? crossing(w.x, nx) : null;
      const cy = w.dir[1] ? crossing(w.y, ny) : null;
      const node = cx ?? cy;
      w.x = nx;
      w.y = ny;
      if (node !== null && Math.random() < 0.45) {
        const options = [[1, 0], [-1, 0], [0, 1], [0, -1]].filter(([dx, dy]) => dx !== -w.dir[0] || dy !== -w.dir[1]);
        const pick = options[Math.floor(Math.random() * options.length)];
        if (w.dir[0]) { w.x = node + w.lane; } else { w.y = node + w.lane; }
        w.dir = pick;
        if (Math.random() < 0.15) w.pause = 0.6 + Math.random() * 2;
      }
      if (w.x < 2 || w.x > maxX + 1 || w.y < 2 || w.y > maxY + 1) {
        w.dir = [-w.dir[0], -w.dir[1]];
        w.x = Math.max(2, Math.min(maxX + 0.99, w.x));
        w.y = Math.max(2, Math.min(maxY + 0.99, w.y));
      }
    }
  }

  #spawnIncome() {
    for (const p of this.plots.values()) {
      const item = this.#item(p.id);
      if (!item || item.level === 0) continue;
      const prod = item.production;
      let text = null;
      let color = "#9dffb8";
      if (prod.budget >= 0.05) text = `+€${short(prod.budget * 3)}`;
      else if (prod.knowledge >= 0.05) {
        text = `+${short(prod.knowledge * 3)} KP`;
        color = "#a9c4ff";
      }
      if (!text) continue;
      const [x, y] = iso(p.x + p.w / 2, p.y + p.d / 2, this.#height(p) + 24);
      this.floaters.push({ x: x + (Math.random() - 0.5) * 20, y, text, color, t: Math.random() * -0.6 });
    }
  }

  // ---------------------------------------------------------------- frame

  #frame(now) {
    if (this.lastFrame !== undefined && now - this.lastFrame < this.frameMs - 1) {
      requestAnimationFrame((t) => this.#frame(t)); // skip: frame cap
      return;
    }
    const dt = Math.min(0.1, (now - (this.lastFrame ?? now)) / 1000);
    this.lastFrame = now;
    this.time += dt;
    if (this.state) {
      this.#moveWalkers(dt);
      if (this.time - this.lastIncome > 3) {
        this.lastIncome = this.time;
        if (this.cam.zoom > 0.55) this.#spawnIncome();
      }
    }
    this.squash = Math.max(0, this.squash - dt * 5);
    this.#draw(dt);
    requestAnimationFrame((t) => this.#frame(t));
  }

  #draw(dt) {
    const { ctx } = this;
    const { w, h, dpr } = this.view;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const sky = ctx.createLinearGradient(0, 0, 0, this.canvas.height);
    sky.addColorStop(0, "#8fd16f");
    sky.addColorStop(1, "#6fb85a");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);

    const z = this.cam.zoom * dpr;
    ctx.setTransform(z, 0, 0, z, (w / 2 - this.cam.x * this.cam.zoom) * dpr, (h / 2 - this.cam.y * this.cam.zoom) * dpr);
    ctx.lineJoin = "round";

    this.#drawGround();
    if (!this.state) return;

    // Painter's algorithm: everything sorted by depth (x + y of its front corner).
    const drawables = [];
    for (const t of this.trees) drawables.push([t.x + t.y, () => drawTree(ctx, t, this.time)]);
    for (const p of this.props) drawables.push([p.x + p.y, () => drawProp(ctx, p)]);
    for (const wk of this.walkers) drawables.push([wk.x + wk.y, () => drawWalker(ctx, wk, this.time)]);
    for (const p of this.plots.values()) drawables.push([p.x + p.w + p.y + p.d - 0.5, () => this.#drawPlot(p)]);
    const [px, py] = PLAZA;
    drawables.push([AVE(px) + AVE(py) + 7.4, () => drawFountain(ctx, AVE(px) + 3.6, AVE(py) + 3.4, this.time)]);
    drawables.sort((a, b) => a[0] - b[0]);
    for (const [, fn] of drawables) fn();

    this.#drawLabels();
    this.#drawAiMarks();
    this.#drawEffects(dt);
  }

  #drawAiMarks() {
    const { ctx } = this;
    for (const [id, mark] of this.aiMarks) {
      const age = this.time - mark.t;
      if (age > 6) {
        this.aiMarks.delete(id);
        continue;
      }
      const p = this.plots.get(id);
      const fade = Math.min(1, (6 - age) / 1.5);
      const grow = (age * 1.6) % 1; // expanding ring, once per ~0.6 s
      for (const [k, alpha] of [[grow, 1 - grow], [0, 1]]) {
        const pad = 0.2 + k * 0.9;
        ctx.globalAlpha = fade * alpha * (k === 0 ? 0.9 : 0.8);
        ctx.strokeStyle = k === 0 ? "#b47cff" : "#e6d4ff";
        ctx.lineWidth = k === 0 ? 4 : 3;
        ctx.beginPath();
        addPoly(ctx, [iso(p.x - pad, p.y - pad), iso(p.x + p.w + pad, p.y - pad),
          iso(p.x + p.w + pad, p.y + p.d + pad), iso(p.x - pad, p.y + p.d + pad)]);
        ctx.stroke();
      }
      ctx.globalAlpha = fade;
      const item = this.#item(id);
      const top = iso(p.x + p.w / 2, p.y + p.d / 2, (item?.level ? this.#height(p) : 30) + 34);
      const bob = Math.sin(this.time * 4) * 3;
      drawPill(ctx, top[0], top[1] - 50 + bob, mark.text, { bg: "#6c3bd1", fg: "#fff", size: 13, border: "#e6d4ff" });
      ctx.globalAlpha = 1;
    }
  }

  #drawGround() {
    const { ctx } = this;
    // The whole map as one grass diamond with a soft border.
    poly(ctx, [iso(-4, -4), iso(MAP_W + 3, -4), iso(MAP_W + 3, MAP_H + 3), iso(-4, MAP_H + 3)], "#7cc860");
    // Checkerboard tint for a tiled look.
    ctx.fillStyle = "rgba(255,255,255,0.045)";
    ctx.beginPath();
    for (let x = -4; x < MAP_W + 3; x += 1) {
      for (let y = -4; y < MAP_H + 3; y += 1) {
        if ((x + y) % 2 === 0) addPoly(ctx, [iso(x, y), iso(x + 1, y), iso(x + 1, y + 1), iso(x, y + 1)]);
      }
    }
    ctx.fill();

    // Lots.
    for (const p of this.plots.values()) this.#drawLot(p);

    // Plaza and parks.
    const [px, py] = PLAZA;
    const plazaX = AVE(px) + 1;
    const plazaY = AVE(py) + 1;
    poly(ctx, [iso(plazaX, plazaY), iso(plazaX + BLOCK, plazaY), iso(plazaX + BLOCK, plazaY + BLOCK), iso(plazaX, plazaY + BLOCK)], "#e7dcc4");
    ctx.strokeStyle = "rgba(150,130,100,0.35)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 1; i < BLOCK * 2; i += 1) {
      line(ctx, iso(plazaX + i / 2, plazaY), iso(plazaX + i / 2, plazaY + BLOCK));
      line(ctx, iso(plazaX, plazaY + i / 2), iso(plazaX + BLOCK, plazaY + i / 2));
    }
    ctx.stroke();
    for (const park of this.parks) drawPark(ctx, park, this.time);

    // Avenues: a stone border and a lighter walkway.
    ctx.beginPath();
    for (let i = 0; i <= COLS; i += 1) addPoly(ctx, rect(AVE(i), 2, 1, AVE(ROWS) - 1));
    for (let j = 0; j <= ROWS; j += 1) addPoly(ctx, rect(2, AVE(j), AVE(COLS) - 1, 1));
    ctx.fillStyle = "#d9d3c7";
    ctx.fill();
    ctx.strokeStyle = "#b9b0a1";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.beginPath();
    for (let i = 0; i <= COLS; i += 1) addPoly(ctx, rect(AVE(i) + 0.15, 2.15, 0.7, AVE(ROWS) - 1.3));
    for (let j = 0; j <= ROWS; j += 1) addPoly(ctx, rect(2.15, AVE(j) + 0.15, AVE(COLS) - 1.3, 0.7));
    ctx.fillStyle = "#ece7dc";
    ctx.fill();
    // Paving joints.
    ctx.strokeStyle = "rgba(160,150,135,0.35)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 0; i <= COLS; i += 1) for (let y = 2; y < AVE(ROWS) + 1; y += 0.5) line(ctx, iso(AVE(i), y), iso(AVE(i) + 1, y));
    for (let j = 0; j <= ROWS; j += 1) for (let x = 2; x < AVE(COLS) + 1; x += 0.5) line(ctx, iso(x, AVE(j)), iso(x, AVE(j) + 1));
    ctx.stroke();

    // Flowers and grass tufts.
    for (const f of this.flowers) {
      const [x, y] = iso(f.x, f.y);
      if (f.tuft) {
        ctx.strokeStyle = "#5aa846";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        line(ctx, [x - 3, y], [x - 4, y - 5]);
        line(ctx, [x, y], [x, y - 6]);
        line(ctx, [x + 3, y], [x + 4, y - 5]);
        ctx.stroke();
      } else {
        ctx.fillStyle = f.c;
        ctx.beginPath();
        ctx.arc(x, y, 1.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  #drawLot(p) {
    const { ctx } = this;
    const item = this.#item(p.id);
    const owned = p.id === "main_hall" || (item && item.level > 0);
    const pad = 0.15;
    const corners = [iso(p.x - pad, p.y - pad), iso(p.x + p.w + pad, p.y - pad), iso(p.x + p.w + pad, p.y + p.d + pad), iso(p.x - pad, p.y + p.d + pad)];
    if (owned) {
      poly(ctx, corners, "#c9c2b4");
      poly(ctx, [iso(p.x, p.y), iso(p.x + p.w, p.y), iso(p.x + p.w, p.y + p.d), iso(p.x, p.y + p.d)], "#b5ad9d");
      return;
    }
    const unlocked = item?.unlocked;
    if (unlocked) {
      poly(ctx, corners, "#b88a5a");
      ctx.strokeStyle = "rgba(90,60,30,0.35)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let i = 0.5; i < p.w; i += 0.5) line(ctx, iso(p.x + i, p.y), iso(p.x + i, p.y + p.d));
      ctx.stroke();
    } else {
      ctx.setLineDash([6, 6]);
      ctx.strokeStyle = "rgba(255,255,255,0.55)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      addPoly(ctx, corners);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  #drawPlot(p) {
    const { ctx } = this;
    const item = this.#item(p.id);
    const owned = p.id === "main_hall" || (item && item.level > 0);
    if (!owned) {
      if (item?.unlocked) drawConstruction(ctx, p, this.time);
      else drawFence(ctx, p);
      return;
    }
    const pulseAge = this.time - (this.pulse.get(p.id) ?? -10);
    let sy = 1;
    if (pulseAge < 0.6) sy = 1 + Math.sin(pulseAge * Math.PI / 0.6) * 0.12;
    if (p.id === "main_hall") sy = 1 - this.squash * 0.06;
    const h = this.#height(p) * sy;
    const hl = this.hover === p.id || this.selected === p.id;
    const disabled = this.#disabled(p.id);
    drawBuilding(ctx, p, h, { hover: hl, time: this.time, level: this.#level(p.id), dim: disabled });
  }

  /** Buildings shut down by an event effect (e.g. "internet down" stops labs). */
  #disabled(id) {
    const mods = this.state?.modifiers ?? [];
    const tags = { computer_lab: "tag:lab", ai_research_center: "tag:ai" };
    return mods.some((m) => m.factor === 0 && (m.target === tags[id]));
  }

  #drawLabels() {
    const { ctx } = this;
    const z = this.cam.zoom;
    this.alertPos = null;
    for (const p of this.plots.values()) {
      const item = this.#item(p.id);
      const info = this.catalog.get(p.id);
      const top = iso(p.x + p.w / 2, p.y + p.d / 2, (item?.level || p.id === "main_hall" ? this.#height(p) : 30) + 34);
      const hovered = this.hover === p.id || this.selected === p.id;
      if (p.id === "main_hall") {
        const name = this.state.university_name;
        drawPill(ctx, top[0], top[1] + 8, `🏛️ ${name}`, { bg: "#1d2b4a", fg: "#ffe9a8", size: 13, border: "#f5c542" });
        if (this.state.pending_event) {
          const bob = Math.sin(this.time * 5) * 4;
          this.alertPos = [top[0], top[1] - 30 + bob];
          drawAlert(ctx, top[0], top[1] - 30 + bob, this.state.pending_event.icon);
        } else if (z > 0.5) {
          drawPill(ctx, top[0], top[1] - 22, "👆 Click to approve paperwork", { bg: "rgba(255,255,255,0.92)", fg: "#2d3a55", size: 11 });
        }
        continue;
      }
      if (!item || !info) continue;
      if (item.level > 0) {
        if (z < 0.55 && !hovered) continue;
        const label = `Lvl ${item.level}`;
        drawPill(ctx, top[0], top[1], `${info.icon} ${label}`, { bg: hovered ? "#ffd24a" : "rgba(29,43,74,0.88)", fg: hovered ? "#2a1d00" : "#fff", size: 12 });
        if (hovered) drawPill(ctx, top[0], top[1] - 24, info.name, { bg: "#fff", fg: "#1d2b4a", size: 12 });
      } else if (item.unlocked) {
        const cost = item.next_cost;
        const ok = this.wallet.budget + 1e-6 >= cost.budget && this.wallet.knowledge + 1e-6 >= cost.knowledge;
        const bob = ok ? Math.sin(this.time * 4 + p.x) * 3 : 0;
        const text = `${info.icon} €${short(cost.budget)}${cost.knowledge ? ` · ${short(cost.knowledge)} KP` : ""}`;
        drawPill(ctx, top[0], top[1] + bob, text, { bg: ok ? "#38c172" : "rgba(60,60,60,0.82)", fg: "#fff", size: 12, border: ok ? "#e8ffe9" : null });
        if (hovered || z > 0.9) drawPill(ctx, top[0], top[1] - 24 + bob, info.name, { bg: "#fff", fg: "#1d2b4a", size: 11 });
      } else if (hovered || z > 1.1) {
        // Locked lot: show what unlocks it (text from the server, e.g. "Requires the rank of Dean.").
        const why = (item.locked_reason ?? "").replace("Requires the rank of ", "at ").replace(/\.$/, "");
        drawPill(ctx, top[0], top[1], `🔒 ${info.name}${why ? ` · unlocks ${why}` : ""}`, { bg: "rgba(40,40,40,0.8)", fg: "#eee", size: 11 });
      }
    }
  }

  #drawEffects(dt) {
    const { ctx } = this;
    // Fast-forwarded demos celebrate a lot: keep the effect lists short for smooth frames.
    if (this.particles.length > 240) this.particles.splice(0, this.particles.length - 240);
    if (this.floaters.length > 40) this.floaters.splice(0, this.floaters.length - 40);
    this.particles = this.particles.filter((p) => (p.t += dt) < 1.2);
    for (const p of this.particles) {
      p.vy += 420 * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.rot += p.vr * dt;
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.globalAlpha = Math.max(0, 1 - p.t / 1.2);
      if (p.confetti) {
        ctx.fillStyle = p.confetti;
        ctx.fillRect(-3, -2, 6, 4);
      } else {
        ctx.fillStyle = "#fffdf4";
        ctx.fillRect(-6, -8, 12, 16);
        ctx.fillStyle = "#c33";
        ctx.fillRect(-4, 2, 8, 3);
      }
      ctx.restore();
    }
    ctx.globalAlpha = 1;
    this.floaters = this.floaters.filter((f) => (f.t += dt) < 1.6);
    for (const f of this.floaters) {
      if (f.t < 0) continue;
      const a = Math.min(1, 2.2 - f.t * 1.4);
      ctx.globalAlpha = Math.max(0, a);
      ctx.font = `900 ${f.big ? 20 : 14}px system-ui, "Segoe UI", sans-serif`;
      ctx.textAlign = "center";
      ctx.lineWidth = 4;
      ctx.strokeStyle = "rgba(20,30,50,0.85)";
      const y = f.y - f.t * 46;
      ctx.strokeText(f.text, f.x, y);
      ctx.fillStyle = f.color;
      ctx.fillText(f.text, f.x, y);
    }
    ctx.globalAlpha = 1;
  }
}

// ============================================================================= drawing helpers

function crossing(a, b) {
  for (let i = 0; i <= Math.max(COLS, ROWS); i += 1) {
    const c = AVE(i) + 0.5;
    if ((a - c) * (b - c) <= 0 && a !== b) return AVE(i);
  }
  return null;
}

function short(v) {
  if (v < 10) return v.toFixed(v < 1 ? 2 : 1).replace(/\.0+$/, "");
  const s = ["", "K", "M", "B", "T", "Qa"];
  const t = Math.min(s.length - 1, Math.floor(Math.log10(v) / 3));
  const n = v / 10 ** (t * 3);
  return `${n.toFixed(n < 10 && t > 0 ? 1 : 0)}${s[t]}`;
}

function pointInPolygon(x, y, pts) {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i, i += 1) {
    const [xi, yi] = pts[i];
    const [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

const rect = (x, y, w, d) => [iso(x, y), iso(x + w, y), iso(x + w, y + d), iso(x, y + d)];

function addPoly(ctx, pts) {
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i += 1) ctx.lineTo(pts[i][0], pts[i][1]);
  ctx.closePath();
}

function poly(ctx, pts, fill, stroke) {
  ctx.beginPath();
  addPoly(ctx, pts);
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1;
    ctx.stroke();
  }
}

function line(ctx, a, b) {
  ctx.moveTo(a[0], a[1]);
  ctx.lineTo(b[0], b[1]);
}

function shadowEllipse(ctx, x, y, rx, ry, alpha = 0.22) {
  ctx.fillStyle = `rgba(20,40,20,${alpha})`;
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill();
}

/** An axis-aligned box: two visible walls and a top. Returns nothing; draws in place. */
function box(ctx, x, y, w, d, z0, h, wall, top, outline = "rgba(40,30,30,0.35)") {
  const left = [iso(x, y + d, z0), iso(x + w, y + d, z0), iso(x + w, y + d, z0 + h), iso(x, y + d, z0 + h)];
  const right = [iso(x + w, y + d, z0), iso(x + w, y, z0), iso(x + w, y, z0 + h), iso(x + w, y + d, z0 + h)];
  const lid = [iso(x, y, z0 + h), iso(x + w, y, z0 + h), iso(x + w, y + d, z0 + h), iso(x, y + d, z0 + h)];
  poly(ctx, left, shade(wall, -0.12), outline);
  poly(ctx, right, shade(wall, -0.3), outline);
  poly(ctx, lid, top ?? shade(wall, 0.15), outline);
}

/** Windows on both visible faces. */
function windows(ctx, x, y, w, d, z0, h, { color = "#9fd6ff", frame = "#ffffff", floors, lit = false, time = 0 } = {}) {
  const nf = floors ?? Math.max(1, Math.floor(h / 18));
  const fh = h / nf;
  const cols = (len) => Math.max(1, Math.round(len * 1.4));
  for (let f = 0; f < nf; f += 1) {
    const z1 = z0 + f * fh + fh * 0.3;
    const z2 = z0 + f * fh + fh * 0.8;
    const cl = cols(w);
    for (let i = 0; i < cl; i += 1) {
      const u0 = x + (i + 0.25) * (w / cl);
      const u1 = x + (i + 0.75) * (w / cl);
      const glow = lit && Math.sin(time * 0.7 + i * 3 + f * 5) > 0.6;
      poly(ctx, [iso(u0, y + d, z1), iso(u1, y + d, z1), iso(u1, y + d, z2), iso(u0, y + d, z2)], glow ? "#fff3a0" : color, frame);
    }
    const cr = cols(d);
    for (let i = 0; i < cr; i += 1) {
      const v0 = y + d - (i + 0.25) * (d / cr);
      const v1 = y + d - (i + 0.75) * (d / cr);
      poly(ctx, [iso(x + w, v0, z1), iso(x + w, v1, z1), iso(x + w, v1, z2), iso(x + w, v0, z2)], shade(color, -0.2), frame);
    }
  }
}

function hipRoof(ctx, x, y, w, d, z, rh, color) {
  const k = Math.min(w, d) / 2 - 0.1;
  const r = [x + k, y + k, x + w - k, y + d - k];
  const A = iso(x, y, z), B = iso(x + w, y, z), C = iso(x + w, y + d, z), D = iso(x, y + d, z);
  const a = iso(r[0], r[1], z + rh), b = iso(r[2], r[1], z + rh), c = iso(r[2], r[3], z + rh), dd = iso(r[0], r[3], z + rh);
  const o = "rgba(30,30,40,0.35)";
  poly(ctx, [A, B, b, a], shade(color, 0.1), o);
  poly(ctx, [D, A, a, dd], shade(color, 0.05), o);
  poly(ctx, [B, C, c, b], shade(color, -0.25), o);
  poly(ctx, [D, C, c, dd], color, o);
  poly(ctx, [a, b, c, dd], shade(color, 0.2), o);
  // Roof tiles: horizontal lines on the front slope.
  ctx.strokeStyle = "rgba(0,0,0,0.12)";
  ctx.beginPath();
  for (let t = 0.25; t < 1; t += 0.25) {
    line(ctx, lerp2(D, dd, t), lerp2(C, c, t));
  }
  ctx.stroke();
}

function gableRoof(ctx, x, y, w, d, z, rh, color) {
  const o = "rgba(30,30,40,0.35)";
  const ridgeA = iso(x, y + d / 2, z + rh);
  const ridgeB = iso(x + w, y + d / 2, z + rh);
  poly(ctx, [iso(x, y, z), iso(x + w, y, z), ridgeB, ridgeA], shade(color, 0.15), o);
  poly(ctx, [iso(x, y + d, z), iso(x + w, y + d, z), ridgeB, ridgeA], color, o);
  poly(ctx, [iso(x + w, y + d, z), iso(x + w, y, z), ridgeB], "#e9e1d2", o);
}

const lerp2 = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];

function columns(ctx, x, y, w, d, h) {
  // A portico on the front-left face: steps, columns and a pediment.
  const px = x + w * 0.25;
  const pw = w * 0.5;
  box(ctx, px - 0.1, y + d, pw + 0.2, 0.55, 0, 4, "#e8e2d6");
  for (let i = 0; i <= 4; i += 1) {
    const cx = px + (pw * i) / 4;
    const [bx, by] = iso(cx, y + d + 0.35, 4);
    ctx.fillStyle = "#fbf8f1";
    ctx.fillRect(bx - 2.2, by - h * 0.62, 4.4, h * 0.62);
    ctx.strokeStyle = "rgba(0,0,0,0.18)";
    ctx.strokeRect(bx - 2.2, by - h * 0.62, 4.4, h * 0.62);
  }
  const z = 4 + h * 0.62;
  box(ctx, px - 0.1, y + d, pw + 0.2, 0.55, z, 5, "#f3eee4");
  poly(ctx, [iso(px - 0.1, y + d + 0.55, z + 5), iso(px + pw + 0.1, y + d + 0.55, z + 5), iso(px + pw / 2, y + d + 0.55, z + 5 + h * 0.22)], "#f7f2e8", "rgba(0,0,0,0.2)");
}

function sign(ctx, x, y, w, d, z, emoji) {
  const [sx, sy] = iso(x + w / 2, y + d, z);
  ctx.fillStyle = "#fff8e6";
  ctx.strokeStyle = "rgba(0,0,0,0.25)";
  ctx.beginPath();
  ctx.ellipse(sx, sy, 11, 9, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.font = "13px 'Segoe UI Emoji', 'Apple Color Emoji', 'Noto Color Emoji', sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(emoji, sx, sy + 1);
  ctx.textBaseline = "alphabetic";
}

function flag(ctx, x, y, z, colors, time, height = 26) {
  const [fx, fy] = iso(x, y, z);
  ctx.strokeStyle = "#555";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(fx, fy);
  ctx.lineTo(fx, fy - height);
  ctx.stroke();
  const wave = Math.sin(time * 4 + x) * 2;
  colors.forEach((c, i) => {
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.moveTo(fx, fy - height + i * 4);
    ctx.lineTo(fx + 16, fy - height + i * 4 + wave);
    ctx.lineTo(fx + 16, fy - height + (i + 1) * 4 + wave);
    ctx.lineTo(fx, fy - height + (i + 1) * 4);
    ctx.fill();
  });
}

function drawBuilding(ctx, p, h, { hover, time, level, dim }) {
  const { x, y, w, d, style } = p;
  const [cx, cy] = iso(x + w / 2, y + d / 2);
  shadowEllipse(ctx, cx + 8, cy + 6, (w + d) * 16, (w + d) * 7, 0.18);
  if (hover) ctx.filter = "brightness(1.12) saturate(1.1)";
  if (dim) ctx.filter = "grayscale(0.8) brightness(0.8)";
  const wall = style.wall;
  const k = style.kind;

  if (k === "kiosk") {
    box(ctx, x + 0.15, y + 0.15, 0.7, 0.7, 0, h, wall);
    // striped awning
    for (let i = 0; i < 4; i += 1) {
      const u0 = x + 0.1 + i * 0.2;
      poly(ctx, [iso(u0, y + 0.95, h), iso(u0 + 0.2, y + 0.95, h), iso(u0 + 0.2, y + 1.15, h - 6), iso(u0, y + 1.15, h - 6)], i % 2 ? "#fff" : style.roof, "rgba(0,0,0,0.2)");
    }
    box(ctx, x + 0.1, y + 0.1, 0.8, 0.8, h, 3, style.roof);
    const [sx, sy] = iso(x + 0.5, y + 0.5, h + 18);
    ctx.font = "16px 'Segoe UI Emoji', 'Apple Color Emoji', sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("☕", sx, sy + Math.sin(time * 3) * 2);
    // steam
    ctx.strokeStyle = "rgba(255,255,255,0.7)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let i = 0; i < 2; i += 1) {
      const t = (time * 0.8 + i * 0.5) % 1;
      ctx.moveTo(sx - 3 + i * 6, sy - 12 - t * 14);
      ctx.quadraticCurveTo(sx + 2 + i * 6, sy - 17 - t * 14, sx - 3 + i * 6, sy - 22 - t * 14);
    }
    ctx.stroke();
    ctx.filter = "none";
    return;
  }

  if (k === "dome") {
    box(ctx, x + 0.3, y + 0.3, w - 0.6, d - 0.6, 0, h * 0.45, wall);
    windows(ctx, x + 0.3, y + 0.3, w - 0.6, d - 0.6, 0, h * 0.45, { floors: 1, color: "#9fd6ff" });
    const [dx, dy] = iso(x + w / 2, y + d / 2, h * 0.45);
    const rx = (w - 0.6) * 22;
    const g = ctx.createRadialGradient(dx - rx * 0.3, dy - rx * 0.55, 5, dx, dy - rx * 0.2, rx * 1.1);
    g.addColorStop(0, "#ffffff");
    g.addColorStop(0.4, style.roof);
    g.addColorStop(1, shade(style.roof, -0.35));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.ellipse(dx, dy, rx, rx * 0.5, 0, 0, Math.PI);
    ctx.ellipse(dx, dy, rx, rx * 0.85 + h * 0.6, 0, Math.PI, 0);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.5)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 1; i < 6; i += 1) {
      ctx.ellipse(dx, dy, rx * (i / 6), rx * 0.85 + h * 0.6, 0, Math.PI, 0);
    }
    ctx.stroke();
    flag(ctx, x + w / 2, y + d / 2, h * 0.45 + rx * 0.85 * 1.6 + h * 0.6, ["#f5c542", "#e94f4f", "#3f7fd8"], time);
    ctx.filter = "none";
    return;
  }

  if (k === "ai") {
    box(ctx, x, y, w, d, 0, h, wall, "#3a4c6d");
    const glow = 0.55 + Math.sin(time * 2) * 0.35;
    windows(ctx, x, y, w, d, 0, h, { color: `rgba(80,230,255,${glow})`, frame: "#0f1828", floors: Math.round(h / 12) });
    box(ctx, x + 1, y + 1, w - 2, d - 2, h, 10, "#18233a");
    const [ax, ay] = iso(x + w / 2, y + d / 2, h + 10);
    ctx.fillStyle = `rgba(80,230,255,${glow})`;
    ctx.beginPath();
    ctx.arc(ax, ay - 14, 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#9fb3cc";
    ctx.beginPath();
    ctx.moveTo(ax, ay);
    ctx.lineTo(ax, ay - 8);
    ctx.stroke();
    sign(ctx, x, y, w, d, 14, style.sign);
    ctx.filter = "none";
    return;
  }

  // Generic building body.
  box(ctx, x, y, w, d, 0, h, wall);
  const glass = k === "glass" || k === "tower";
  windows(ctx, x, y, w, d, 0, h, {
    color: glass ? "#bfe6ff" : "#a8d8f0",
    frame: k === "factory" ? "#666" : "#fff",
    lit: true,
    time,
    floors: Math.max(1, Math.round(h / (glass ? 14 : 20))),
  });
  // Brick-ish base band.
  poly(ctx, [iso(x, y + d, 0), iso(x + w, y + d, 0), iso(x + w, y + d, 5), iso(x, y + d, 5)], shade(wall, -0.35));
  poly(ctx, [iso(x + w, y + d, 0), iso(x + w, y, 0), iso(x + w, y, 5), iso(x + w, y + d, 5)], shade(wall, -0.45));

  if (k === "hall" || k === "faculty" || k === "palace") {
    hipRoof(ctx, x - 0.15, y - 0.15, w + 0.3, d + 0.3, h, Math.min(w, d) * 9, style.roof);
    columns(ctx, x, y, w, d, Math.min(h, 46));
    if (k === "palace") {
      const [dx, dy] = iso(x + w / 2, y + d / 2, h + Math.min(w, d) * 9);
      const g = ctx.createRadialGradient(dx - 6, dy - 16, 2, dx, dy - 8, 22);
      g.addColorStop(0, "#fff1b8");
      g.addColorStop(1, "#b8860b");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.ellipse(dx, dy - 4, 16, 18, 0, Math.PI, 0);
      ctx.fill();
      ctx.font = "16px 'Segoe UI Emoji', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("👑", dx, dy - 22);
    }
    if (k === "faculty") {
      flag(ctx, x + w - 0.3, y + 0.3, h + Math.min(w, d) * 9 * 0.4, [style.wall, "#ffffff", style.roof], time, 30);
      // Level stars on the roof edge.
      const [sx, sy] = iso(x + w, y + d / 2, h + 4);
      ctx.font = "bold 10px system-ui, sans-serif";
      ctx.fillStyle = "#ffd24a";
      ctx.textAlign = "center";
      ctx.fillText("★".repeat(Math.min(5, level)), sx + 12, sy);
    }
    if (p.id === "main_hall") {
      // Clock tower.
      const tx = x + w / 2 - 0.6;
      const ty = y + d / 2 - 0.6;
      const tz = h + Math.min(w, d) * 9 * 0.7;
      box(ctx, tx, ty, 1.2, 1.2, h, Math.min(w, d) * 9 * 0.7 + 22, "#f3e7cc");
      const [kx, ky] = iso(tx + 0.6, ty + 1.2, tz + 12);
      ctx.fillStyle = "#fff";
      ctx.strokeStyle = "#333";
      ctx.beginPath();
      ctx.arc(kx, ky, 7, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      const ang = time * 0.5;
      ctx.beginPath();
      ctx.moveTo(kx, ky);
      ctx.lineTo(kx + Math.cos(ang) * 5, ky + Math.sin(ang) * 5);
      ctx.moveTo(kx, ky);
      ctx.lineTo(kx + Math.cos(ang / 12) * 3.5, ky + Math.sin(ang / 12) * 3.5);
      ctx.stroke();
      hipRoof(ctx, tx - 0.1, ty - 0.1, 1.4, 1.4, tz + 22, 18, style.roof);
      flag(ctx, tx + 0.7, ty + 0.7, tz + 40, ["#3f8f88", "#f5c542"], time, 22);
    }
  } else if (k === "gable") {
    gableRoof(ctx, x - 0.1, y - 0.1, w + 0.2, d + 0.2, h, 18, style.roof);
    const [dx, dy] = iso(x + w * 0.5, y + d, 0);
    ctx.fillStyle = "#5b3a22";
    ctx.fillRect(dx - 5, dy - 14, 10, 14);
  } else if (k === "tower") {
    box(ctx, x + 0.3, y + 0.3, w - 0.6, d - 0.6, h, 6, shade(wall, -0.05));
    hipRoof(ctx, x + 0.5, y + 0.5, w - 1, d - 1, h + 6, 16, style.roof);
    flag(ctx, x + 0.4, y + d - 0.4, h + 6, ["#e94f4f", "#ffffff", "#3f7fd8"], time);
    flag(ctx, x + w - 0.4, y + d - 0.4, h + 6, ["#45b07a", "#ffffff", "#f2b33d"], time);
    flag(ctx, x + w - 0.4, y + 0.4, h + 6, ["#9a5fd0", "#f5c542"], time);
  } else {
    // Flat roof with a parapet + rooftop details.
    box(ctx, x + 0.15, y + 0.15, w - 0.3, d - 0.3, h, 2, shade(style.roof, 0.1), shade(style.roof, -0.1));
    if (k === "factory") {
      for (let i = 0; i < 2; i += 1) {
        const chx = x + 0.6 + i * 1.3;
        box(ctx, chx, y + 0.6, 0.55, 0.55, h, 26, "#7d848c");
        const [sx, sy] = iso(chx + 0.27, y + 0.87, h + 30);
        for (let j = 0; j < 3; j += 1) {
          const t = (time * 0.35 + j / 3 + i * 0.2) % 1;
          ctx.fillStyle = `rgba(255,255,255,${0.75 * (1 - t)})`;
          ctx.fillRect(sx - 4 + t * 14, sy - t * 34, 7, 9); // paper "smoke"
        }
      }
    } else if (k === "glass") {
      box(ctx, x + w - 1.4, y + 0.4, 1, 1, h, 6, "#dfe7ee");
      const [ax, ay] = iso(x + 1, y + 1, h);
      ctx.strokeStyle = "#556";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(ax, ay - 24);
      ctx.stroke();
      ctx.fillStyle = Math.sin(time * 4) > 0 ? "#ff4d4d" : "#7a1f1f";
      ctx.beginPath();
      ctx.arc(ax, ay - 25, 2.5, 0, Math.PI * 2);
      ctx.fill();
    } else if (k === "robot") {
      const [sx, sy] = iso(x + w / 2, y + d / 2, h + 4);
      ctx.fillStyle = "#e9edf2";
      ctx.strokeStyle = "#667";
      ctx.save();
      ctx.translate(sx, sy - 10);
      ctx.rotate(Math.sin(time) * 0.4);
      ctx.beginPath();
      ctx.ellipse(0, 0, 14, 7, -0.4, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    } else {
      // AC units.
      box(ctx, x + 0.5, y + 0.5, 0.6, 0.6, h, 6, "#cfd3d6");
      box(ctx, x + w - 1.2, y + d - 1.2, 0.6, 0.6, h, 6, "#cfd3d6");
    }
  }
  if (k !== "gable") sign(ctx, x, y, w, d, Math.min(h * 0.5, 26), style.sign);
  ctx.filter = "none";
}

function drawConstruction(ctx, p, time) {
  const { x, y, w, d } = p;
  // Scaffolding outline and a crane.
  ctx.strokeStyle = "#d9962b";
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (const [cx, cy] of [[x, y + d], [x + w, y + d], [x + w, y]]) {
    const [bx, by] = iso(cx, cy);
    ctx.moveTo(bx, by);
    ctx.lineTo(bx, by - 18);
  }
  line(ctx, iso(x, y + d, 18), iso(x + w, y + d, 18));
  line(ctx, iso(x + w, y + d, 18), iso(x + w, y, 18));
  ctx.stroke();
  // Cones.
  for (const [cx, cy] of [[x + 0.3, y + d - 0.3], [x + w - 0.3, y + d - 0.3]]) {
    const [bx, by] = iso(cx, cy);
    ctx.fillStyle = "#ff7a1a";
    ctx.beginPath();
    ctx.moveTo(bx - 4, by);
    ctx.lineTo(bx, by - 11);
    ctx.lineTo(bx + 4, by);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.fillRect(bx - 2, by - 6, 4, 2);
  }
  // Sign post.
  const [sx, sy] = iso(x + w / 2, y + d / 2);
  ctx.fillStyle = "#6b4a2b";
  ctx.fillRect(sx - 1.5, sy - 22, 3, 22);
  ctx.fillStyle = "#ffcf3f";
  ctx.strokeStyle = "#6b4a2b";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.rect(sx - 14, sy - 34, 28, 14);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#3b2a10";
  ctx.font = "900 8px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("BUILD", sx, sy - 24 + Math.sin(time * 3) * 0.3);
}

function drawFence(ctx, p) {
  const { x, y, w, d } = p;
  ctx.strokeStyle = "rgba(255,255,255,0.75)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  const corners = [[x, y + d], [x + w, y + d], [x + w, y]];
  for (let i = 0; i < corners.length - 1; i += 1) {
    const [ax, ay] = corners[i];
    const [bx, by] = corners[i + 1];
    const steps = Math.max(w, d) * 2;
    for (let s = 0; s <= steps; s += 1) {
      const px = ax + ((bx - ax) * s) / steps;
      const py = ay + ((by - ay) * s) / steps;
      const [sx, sy] = iso(px, py);
      ctx.moveTo(sx, sy);
      ctx.lineTo(sx, sy - 8);
    }
    line(ctx, iso(ax, ay, 6), iso(bx, by, 6));
  }
  ctx.stroke();
  const [sx, sy] = iso(x + w / 2, y + d / 2);
  ctx.font = "18px 'Segoe UI Emoji', sans-serif";
  ctx.textAlign = "center";
  ctx.globalAlpha = 0.7;
  ctx.fillText("🔒", sx, sy);
  ctx.globalAlpha = 1;
}

function drawTree(ctx, t, time) {
  const [x, y] = iso(t.x, t.y);
  const s = t.size;
  shadowEllipse(ctx, x + 4, y, 13 * s, 6 * s);
  ctx.fillStyle = "#7a5233";
  ctx.fillRect(x - 2 * s, y - 12 * s, 4 * s, 12 * s);
  const sway = Math.sin(time * 1.3 + t.x * 2) * 0.8;
  if (t.kind === "pine") {
    for (let i = 0; i < 3; i += 1) {
      ctx.fillStyle = shade("#2f7d4a", i * 0.08);
      ctx.beginPath();
      ctx.moveTo(x - (13 - i * 3) * s + sway, y - (10 + i * 10) * s);
      ctx.lineTo(x + sway, y - (32 + i * 9) * s);
      ctx.lineTo(x + (13 - i * 3) * s + sway, y - (10 + i * 10) * s);
      ctx.fill();
    }
    return;
  }
  const blobs = [[-6, -20, 10], [6, -21, 10], [0, -29, 11], [0, -18, 11]];
  for (const [bx, by, r] of blobs) {
    ctx.fillStyle = shade(t.color, by < -25 ? 0.12 : -0.05);
    ctx.beginPath();
    ctx.arc(x + bx * s + sway, y + by * s, r * s, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "rgba(255,255,255,0.18)";
  ctx.beginPath();
  ctx.arc(x - 3 * s + sway, y - 32 * s, 5 * s, 0, Math.PI * 2);
  ctx.fill();
}

function drawProp(ctx, p) {
  const [x, y] = iso(p.x, p.y);
  if (p.kind === "lamp") {
    ctx.fillStyle = "#3b4352";
    ctx.fillRect(x - 1, y - 26, 2, 26);
    ctx.fillStyle = "#fff4c2";
    ctx.beginPath();
    ctx.arc(x, y - 27, 3.5, 0, Math.PI * 2);
    ctx.fill();
    return;
  }
  ctx.fillStyle = "#8b5a33";
  ctx.beginPath();
  addPoly(ctx, [[x - 10, y - 4], [x + 6, y - 12], [x + 10, y - 10], [x - 6, y - 2]]);
  ctx.fill();
  ctx.fillStyle = "#6b4426";
  ctx.fillRect(x - 8, y - 4, 1.5, 5);
  ctx.fillRect(x + 6, y - 11, 1.5, 5);
}

function drawWalker(ctx, w, time) {
  const [x, y] = iso(w.x, w.y);
  const moving = w.pause <= 0;
  const bob = moving ? Math.abs(Math.sin(time * 10 + w.phase)) * 1.6 : 0;
  shadowEllipse(ctx, x, y, 4, 2, 0.25);
  const staffColor = w.staff ? STAFF_LOOK[w.staff] : null;
  // legs
  ctx.strokeStyle = "#2d3240";
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  const swing = moving ? Math.sin(time * 10 + w.phase) * 2 : 0;
  ctx.moveTo(x - 1.2, y - 6);
  ctx.lineTo(x - 1.2 + swing, y);
  ctx.moveTo(x + 1.2, y - 6);
  ctx.lineTo(x + 1.2 - swing, y);
  ctx.stroke();
  // body
  ctx.fillStyle = staffColor ?? w.shirt;
  ctx.beginPath();
  ctx.ellipse(x, y - 9 - bob, 3.6, 4.6, 0, 0, Math.PI * 2);
  ctx.fill();
  if (!w.staff) {
    ctx.fillStyle = "#5a4636"; // backpack
    ctx.fillRect(x + (w.dir[0] + w.dir[1] > 0 ? -4.5 : 2), y - 12 - bob, 2.5, 5);
  } else if (w.staff === "professor") {
    ctx.fillStyle = "#111"; // mortarboard
    ctx.fillRect(x - 4, y - 20 - bob, 8, 1.8);
  } else if (w.staff === "ai_professor") {
    ctx.fillStyle = "#57e3ff";
    ctx.fillRect(x - 2.5, y - 17.5 - bob, 5, 1.5);
  }
  ctx.fillStyle = w.staff === "ai_professor" ? "#c8d3e0" : w.skin;
  ctx.beginPath();
  ctx.arc(x, y - 16 - bob, 3.2, 0, Math.PI * 2);
  ctx.fill();
}

function drawFountain(ctx, fx, fy, time) {
  const [cx, cy] = iso(fx, fy);
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(1.45, 1.45);
  drawFountainBody(ctx, 0, 0, time);
  ctx.restore();
}

function drawFountainBody(ctx, x, y, time) {
  ctx.fillStyle = "#b9b3a6";
  ctx.beginPath();
  ctx.ellipse(x, y, 46, 23, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#cfc9bc";
  ctx.beginPath();
  ctx.ellipse(x, y - 4, 46, 23, 0, 0, Math.PI * 2);
  ctx.fill();
  const g = ctx.createLinearGradient(0, y - 22, 0, y + 14);
  g.addColorStop(0, "#7fd3f5");
  g.addColorStop(1, "#3f9fd0");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.ellipse(x, y - 5, 39, 18, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,0.5)";
  ctx.lineWidth = 1;
  for (let i = 0; i < 2; i += 1) {
    const r = ((time * 0.6 + i * 0.5) % 1) * 30;
    ctx.globalAlpha = 1 - r / 30;
    ctx.beginPath();
    ctx.ellipse(x, y - 5, r + 6, (r + 6) / 2, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#d8d2c6";
  ctx.fillRect(x - 4, y - 30, 8, 26);
  ctx.beginPath();
  ctx.ellipse(x, y - 30, 12, 5, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(190,235,255,0.9)";
  for (let i = 0; i < 10; i += 1) {
    const t = (time * 1.2 + i / 10) % 1;
    const ang = (i / 10) * Math.PI * 2;
    const px = x + Math.cos(ang) * t * 20;
    const py = y - 34 - Math.sin(t * Math.PI) * 14 + Math.sin(ang) * t * 8;
    ctx.beginPath();
    ctx.arc(px, py, 1.8, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawPark(ctx, park, time) {
  const { x, y, kind } = park;
  if (kind === "pond") {
    const [cx, cy] = iso(x + 3, y + 3);
    ctx.fillStyle = "#e6d9a8";
    ctx.beginPath();
    ctx.ellipse(cx, cy, 92, 44, 0, 0, Math.PI * 2);
    ctx.fill();
    const g = ctx.createLinearGradient(0, cy - 40, 0, cy + 40);
    g.addColorStop(0, "#6fc6ea");
    g.addColorStop(1, "#3a8fc5");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.ellipse(cx, cy, 82, 38, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    const dx = Math.sin(time * 0.3) * 30;
    ctx.beginPath();
    ctx.ellipse(cx + dx, cy - 4, 6, 4, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(cx + dx + 5, cy - 9, 3, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#f5a623";
    ctx.fillRect(cx + dx + 7, cy - 10, 3, 1.5);
  } else if (kind === "field") {
    poly(ctx, rect(x + 0.3, y + 0.3, 5.4, 5.4), "#4fae4f");
    ctx.strokeStyle = "rgba(255,255,255,0.85)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    addPoly(ctx, rect(x + 0.6, y + 0.6, 4.8, 4.8));
    line(ctx, iso(x + 3, y + 0.6), iso(x + 3, y + 5.4));
    ctx.stroke();
    const [cx, cy] = iso(x + 3, y + 3);
    ctx.beginPath();
    ctx.ellipse(cx, cy, 22, 11, 0, 0, Math.PI * 2);
    ctx.stroke();
    const bx = cx + Math.sin(time * 1.7) * 40;
    const by = cy + Math.cos(time * 1.1) * 12;
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.arc(bx, by - 3, 3, 0, Math.PI * 2);
    ctx.fill();
  } else {
    poly(ctx, rect(x + 1, y + 1, 4, 4), "#8fd46f");
    for (let i = 0; i < 4; i += 1) {
      const [cx, cy] = iso(x + 1.5 + i, y + 1.5 + ((i * 7) % 3));
      ["#ff6f91", "#ffd166", "#ffffff", "#c792ea"].forEach((c, j) => {
        ctx.fillStyle = c;
        ctx.beginPath();
        ctx.arc(cx + j * 6 - 9, cy + (j % 2) * 4, 3, 0, Math.PI * 2);
        ctx.fill();
      });
    }
  }
}

function drawPill(ctx, x, y, text, { bg, fg, size = 12, border = null }) {
  ctx.font = `800 ${size}px system-ui, "Segoe UI", "Segoe UI Emoji", sans-serif`;
  const w = ctx.measureText(text).width + 16;
  const h = size + 10;
  ctx.fillStyle = "rgba(0,0,0,0.22)";
  roundRect(ctx, x - w / 2, y - h / 2 + 2, w, h, h / 2);
  ctx.fill();
  ctx.fillStyle = bg;
  roundRect(ctx, x - w / 2, y - h / 2, w, h, h / 2);
  ctx.fill();
  if (border) {
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }
  ctx.fillStyle = fg;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, y + 1);
  ctx.textBaseline = "alphabetic";
}

function drawAlert(ctx, x, y, icon) {
  ctx.fillStyle = "rgba(0,0,0,0.25)";
  ctx.beginPath();
  ctx.arc(x, y + 3, 19, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#ff5a4f";
  ctx.strokeStyle = "#fff";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(x, y, 19, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(x - 6, y + 16);
  ctx.lineTo(x, y + 27);
  ctx.lineTo(x + 6, y + 16);
  ctx.fillStyle = "#ff5a4f";
  ctx.fill();
  ctx.font = "18px 'Segoe UI Emoji', 'Apple Color Emoji', sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(icon || "❗", x, y + 1);
  ctx.textBaseline = "alphabetic";
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

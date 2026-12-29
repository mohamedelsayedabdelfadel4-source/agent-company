"use strict";
/* المكتب — «الطابق»: مخطط أرضي بمقاس ورقة رسم.
   اللافتات فوق المكاتب اتشالت خلاص: القسم اسمه مرة واحدة في هيدر منطقته،
   وأسماء الناس بتظهر في لوحة جنب، والاسم بيطلع على الشاشة لحظة الوقوف على كرسي واحد. */

const D = window.OfficeData;
const NS = "http://www.w3.org/2000/svg";

const REPO = "mohamedelsayedabdelfadel4-source/agent-company";
const RECRUIT_URL = "https://github.com/" + REPO + "/actions/workflows/recruit.yml";
const ISSUE_URL = "https://github.com/" + REPO + "/issues/new";

const ORDER = ["design", "engineering", "media", "qa", "marketing", "research",
  "management", "sales", "support", "finance", "product"];
const ROWS = [ORDER.slice(0, 4), ORDER.slice(4, 8), ORDER.slice(8, 11)];

/* ---------- اللبس: لكل قسم طابعه، والمدير بدلة ---------- */
const DRESS = {
  management: { shirts: ["#dfe4ea", "#ccd4de", "#e6e9ee"], suits: ["#1e2128", "#242830"], tie: "#b08a4e" },
  design: { shirts: ["#b4644a", "#7a7b4f", "#c08b3e", "#c9b18a", "#8d6a5b"], suits: ["#2a2622", "#312b25"], tie: "#b4644a" },
  engineering: { shirts: ["#5b7fa6", "#6b7684", "#4a6a8a", "#7d94ab"], suits: ["#222a33", "#1e242c"], tie: "#5b7fa6" },
  qa: { shirts: ["#4e7a5e", "#6c7a6b", "#5f7d72"], suits: ["#1f2a24", "#242c26"], tie: "#4e7a5e" },
  marketing: { shirts: ["#c4634f", "#4e8a85", "#c58a5e", "#a05a6b"], suits: ["#2b2320", "#262b2b"], tie: "#c4634f" },
  media: { shirts: ["#3a3a3e", "#d6d2c8", "#5c5a58"], suits: ["#1a1a1c", "#222224"], tie: "#c9a96a" },
  research: { shirts: ["#5a5e8c", "#b7a98a", "#6b6f9a"], suits: ["#232635", "#2a2c38"], tie: "#5a5e8c" },
  sales: { shirts: ["#3d5378", "#7e9ab8", "#4a6b90"], suits: ["#1d2431", "#232b38"], tie: "#3d5378" },
  support: { shirts: ["#8a7ba6", "#5c8a88", "#7d86a8"], suits: ["#262334", "#232b2b"], tie: "#8a7ba6" },
  finance: { shirts: ["#6e7378", "#a08e6e", "#8a9199"], suits: ["#24262a", "#2a2823"], tie: "#a08e6e" },
  product: { shirts: ["#77754f", "#9a9484", "#8b8468"], suits: ["#252620", "#2b2a24"], tie: "#77754f" },
};
const SKINS = ["#e8c4a2", "#dcae84", "#c9905f", "#ab7345", "#8d5837", "#6d4326"];
const HAIRS = ["#1b1916", "#2e2620", "#43332a", "#5c4632", "#8d8177", "#c3bdb4"];

function hash(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
function rng(seed) {
  let s = hash(seed) || 7;
  return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
}

function look(seat) {
  const r = rng(seat.id + "|" + seat.dept);
  const dress = DRESS[seat.dept] || DRESS.management;
  const pick = (arr, x) => arr[Math.floor(x * arr.length) % arr.length];
  const isMgr = seat.isManager;
  const hairRoll = r();
  const style = isMgr ? (hairRoll < 0.72 ? 0 : hairRoll < 0.88 ? 3 : 4)
    : hairRoll < 0.5 ? 0 : hairRoll < 0.66 ? 1 : hairRoll < 0.82 ? 2 : hairRoll < 0.92 ? 4 : 3;
  return {
    garment: isMgr ? pick(dress.suits, r()) : pick(dress.shirts, r()),
    tie: dress.tie,
    skin: pick(SKINS, r()),
    hair: pick(HAIRS, r()),
    style,
    sw: (isMgr ? 1.08 : 0.92) + r() * 0.2,
    sd: 0.92 + r() * 0.18,
    head: (isMgr ? 6.0 : 5.4) + r() * 0.6,
  };
}

/* ---------- تخطيط الورقة ---------- */
const FRAME = 20;

function isPhone() { return window.innerWidth <= 900; }

function layout() {
  const phone = isPhone();
  if (phone) {
    const W = 360, PAD = 10, ZW = W - PAD * 2, ZH = 118, GAP = 10;
    const zones = ORDER.map((id, i) => ({
      id, x: PAD, y: PAD + i * (ZH + GAP), w: ZW, h: ZH, phone: true,
    }));
    return { vb: [0, 0, W, PAD * 2 + ORDER.length * ZH + (ORDER.length - 1) * GAP], zones, phone };
  }
  const stage = document.getElementById("stage");
  const sw = Math.max(600, stage.clientWidth - 40);
  const sh = Math.max(420, stage.clientHeight - 70);
  const W = 1240;
  const H = Math.round(W * (sh / sw));
  const PAD = 44, GAP = 20;
  const rowH = (H - PAD * 2 - GAP * 2) / 3;
  const zones = [];
  ROWS.forEach((row, r) => {
    const cw = (W - PAD * 2 - GAP * (row.length - 1)) / row.length;
    row.forEach((id, c) => {
      zones.push({ id, x: PAD + c * (cw + GAP), y: PAD + r * (rowH + GAP), w: cw, h: rowH, phone: false });
    });
  });
  return { vb: [0, 0, W, H], zones, phone: false };
}

/* ---------- عناصر ---------- */
function el(tag, attrs, kids) {
  const n = document.createElementNS(NS, tag);
  if (attrs) Object.keys(attrs).forEach((k) => {
    if (attrs[k] != null) n.setAttribute(k, attrs[k]);
  });
  (kids || []).forEach((k) => n.appendChild(k));
  return n;
}
function text(x, y, str, cls, anchor) {
  const t = el("text", { x, y, class: cls, "text-anchor": anchor || "start", direction: "rtl" });
  t.textContent = str;
  return t;
}

let DATA = null;
let VIEW = null;
let selected = null;
let activeDept = "management";
let deskIndex = new Map();
let CANDS = null;          /* null = لسه بيتحمّل، [] = مفيش ترشيحات */
let CANDS_ERR = false;

function seatById(id) { return DATA.bySeat.get(id); }

function person(g, x, y, seat, l) {
  const mgr = seat.isManager;
  const cw = (mgr ? 26 : 22), ch = mgr ? 16 : 14;
  g.appendChild(el("rect", {
    x: x - cw / 2, y: y - ch / 2, width: cw, height: ch, rx: 5,
    class: "chair" + (mgr ? " mgr" : ""),
  }));
  if (mgr) {
    g.appendChild(el("rect", { x: x - cw / 2 - 2.4, y: y - ch / 2 + 2, width: 2, height: ch - 4, rx: 1, fill: "rgba(201,169,106,.5)" }));
    g.appendChild(el("rect", { x: x + cw / 2 + 0.4, y: y - ch / 2 + 2, width: 2, height: ch - 4, rx: 1, fill: "rgba(201,169,106,.5)" }));
  }
  g.appendChild(el("ellipse", {
    cx: x + 0.8, cy: y + 4.2, rx: l.head * 1.72 * l.sw, ry: l.head * 1.06 * l.sd,
    fill: "rgba(0,0,0,.4)", filter: "url(#soft)",
  }));
  g.appendChild(el("ellipse", {
    cx: x, cy: y + 3.0, rx: l.head * 1.72 * l.sw, ry: l.head * 1.08 * l.sd,
    fill: l.garment, class: "shoulders",
  }));
  if (mgr) {
    g.appendChild(el("rect", { x: x - 1, y: y + l.head * 0.4, width: 2, height: l.head * 0.9, rx: 0.6, fill: l.tie, opacity: 0.95 }));
  } else {
    g.appendChild(el("path", {
      d: `M ${x - 2.6} ${y + l.head * 0.5} L ${x} ${y + l.head * 1.15} L ${x + 2.6} ${y + l.head * 0.5}`,
      fill: "none", stroke: "rgba(255,255,255,.5)", "stroke-width": 1, "stroke-linecap": "round",
    }));
  }
  if (l.style === 1) g.appendChild(el("circle", { cx: x, cy: y - l.head - 1.6, r: l.head * 0.52, fill: l.hair }));
  if (l.style === 2) g.appendChild(el("ellipse", { cx: x, cy: y - 0.8, rx: l.head + 2.2, ry: l.head + 1.4, fill: l.hair }));
  g.appendChild(el("circle", { cx: x, cy: y, r: l.head, fill: l.style === 3 ? l.skin : l.hair }));
  if (l.style !== 3) {
    g.appendChild(el("circle", { cx: x, cy: y + l.head * 0.5, r: l.head * 0.62, fill: l.skin }));
  }
}

function deskGroup(seat, cx, cy, dw, dh) {
  const l = look(seat);
  const g = el("g", { class: "desk" + (seat.isManager ? " mgr-desk" : ""), "data-seat": seat.id });
  g.appendChild(el("rect", { x: cx - dw / 2, y: cy - dh / 2, width: dw, height: dh, rx: 3, class: "desk-top" }));
  g.appendChild(el("rect", { x: cx - dw / 2 + 5, y: cy - dh / 2 + 2.4, width: dw - 10, height: 1.6, rx: 0.8, class: "desk-screen" }));
  person(g, cx, cy - dh / 2 - 9, seat, l);
  g.appendChild(el("circle", {
    cx: cx + dw / 2 - 4.5, cy: cy + dh / 2 - 4.5, r: 2.3, class: "status-dot",
    fill: seat.statusColor, opacity: seat.statusKey === "idle" ? 0.55 : 1,
  }));
  if (seat.statusKey === "working") g.classList.add("working");
  return g;
}

function renderPlan() {
  const svg = document.getElementById("plan");
  const L = layout();
  VIEW = L;
  svg.setAttribute("viewBox", L.vb.join(" "));
  if (!L.phone) {
    const stage = document.getElementById("stage");
    svg.style.width = (stage.clientWidth - 40) + "px";
    svg.style.height = (stage.clientHeight - 70) + "px";
  } else {
    svg.style.width = "100%";
    svg.style.height = "auto";
  }
  svg.innerHTML = "";
  deskIndex.clear();
  /* مقياس الرسم: الخطوط في الـSVG بتتصغّر مع التصغير، فبنطلّع المقياس للـCSS
     عشان اللافتات تفضل بمقاسها الحقيقي مهما كان عرض الشاشة */
  {
    const r = svg.getBoundingClientRect();
    const k = (r.width && L.vb[2]) ? (r.width / L.vb[2]) : 1;
    svg.style.setProperty("--k", String(k.toFixed(4)));
  }

  svg.appendChild(el("defs", {}, [
    el("filter", { id: "soft", x: "-50%", y: "-50%", width: "200%", height: "200%" }, [
      el("feGaussianBlur", { stdDeviation: 3 }),
    ]),
  ]));

  if (!L.phone) {
    const W = L.vb[2], H = L.vb[3];
    const frame = el("g", { class: "sheet-frame" });
    frame.appendChild(el("rect", {
      x: FRAME, y: FRAME, width: W - FRAME * 2, height: H - FRAME * 2,
      fill: "none", stroke: "rgba(201,169,106,.14)", "stroke-width": 1,
    }));
    const mark = (x, y, dx, dy) => frame.appendChild(el("path", {
      d: `M ${x} ${y + dy * 12} L ${x} ${y} L ${x + dx * 12} ${y}`,
      fill: "none", stroke: "rgba(201,169,106,.34)", "stroke-width": 1,
    }));
    mark(FRAME - 7, FRAME - 7, 1, 1); mark(W - FRAME + 7, FRAME - 7, -1, 1);
    mark(FRAME - 7, H - FRAME + 7, 1, -1); mark(W - FRAME + 7, H - FRAME + 7, -1, -1);
    const cx = W - FRAME - 13, cy = FRAME + 11;
    frame.appendChild(el("circle", { cx, cy, r: 11, fill: "none", stroke: "rgba(201,169,106,.28)", "stroke-width": 1 }));
    frame.appendChild(el("path", { d: `M ${cx} ${cy - 7} L ${cx + 3.4} ${cy + 2.4} L ${cx} ${cy + 0.6} L ${cx - 3.4} ${cy + 2.4} Z`, fill: "rgba(201,169,106,.55)" }));
    frame.appendChild(text(cx, cy + 10.5, "ش", "zone-idx", "middle"));
    const sx = W / 2 - 58, sy = H - FRAME - 12;
    frame.appendChild(el("line", { x1: sx, x2: sx + 116, y1: sy, y2: sy, stroke: "rgba(255,255,255,.18)", "stroke-width": 1 }));
    for (let i = 0; i <= 4; i += 1) {
      frame.appendChild(el("line", {
        x1: sx + i * 29, x2: sx + i * 29, y1: sy - (i % 2 ? 3 : 5), y2: sy,
        stroke: "rgba(255,255,255,.22)", "stroke-width": 1,
      }));
    }
    svg.appendChild(frame);
  }

  L.zones.forEach((zone, zi) => {
    const dept = DATA.byId.get(zone.id);
    if (!dept) return;
    const g = el("g", { class: "zone", "data-dept": zone.id });
    g.appendChild(el("rect", {
      x: zone.x, y: zone.y, width: zone.w, height: zone.h, rx: 8,
      class: "zone-plate", fill: dept.color, "fill-opacity": 0.055,
      stroke: dept.color, "stroke-opacity": 0.22,
    }));
    const head = zone.phone ? 34 : 44;
    /* صف اللافتة: شريط بارتفاع ثابت فوق الكروت، عشان اسم القسم ما ينزلش على أول مكتب
       مهما كان عدد الموظفين في الصف */
    g.appendChild(el("rect", {
      x: zone.x, y: zone.y, width: zone.w, height: head, rx: 8,
      class: "zone-head", fill: dept.color, "fill-opacity": 0.13,
    }));
    g.appendChild(el("line", {
      x1: zone.x + 10, x2: zone.x + zone.w - 10, y1: zone.y + head, y2: zone.y + head,
      stroke: dept.color, "stroke-opacity": 0.18, class: "zone-rule",
    }));
    g.appendChild(el("rect", {
      x: zone.x + zone.w - 8, y: zone.y + head - 27, width: 2.4, height: 15, rx: 1.2,
      fill: dept.color, opacity: 0.85,
    }));
    g.appendChild(text(zone.x + zone.w - 16, zone.y + head - 14, dept.name, "zone-name", "start"));
    if (!zone.phone) {
      g.appendChild(text(zone.x + 14, zone.y + 16, String(zi + 1).padStart(2, "0"), "zone-idx", "start"));
    }

    const seats = [].concat(dept.manager ? [dept.manager] : [], dept.staff);
    if (zone.phone) {
      /* كل مكتب جوه حدود القسم: العرض بيتحسب من المساحة المتاحة، مش رقم ثابت */
      const n = Math.max(1, seats.length);
      const gap = n > 4 ? 6 : 8;
      const inner = zone.w - 24;
      const dw = Math.min(58, (inner - gap * (n - 1)) / n);
      const total = n * dw + (n - 1) * gap;
      let x = zone.x + (zone.w - total) / 2 + dw / 2;
      const cy = zone.y + head + 30 + 19; /* ٣٤ شريط + ٣٠ مسافة + نص ارتفاع المكتب */
      seats.forEach((seat) => {
        const node = deskGroup(seat, x, cy, dw, 38);
        g.appendChild(node);
        deskIndex.set(seat.id, node);
        x += dw + gap;
      });
    } else {
      if (dept.manager) {
        /* المدير تحت شريط اسم القسم: الشخص بيطلع ٣٧ وحدة فوق مركز المكتب، فالمركز بعد الشريط
         بـ٣٤ وحدة عشان الرأس ما يدخلش في اللافتة */
        const node = deskGroup(dept.manager, zone.x + zone.w / 2, zone.y + head + 34, 96, 44);
        g.appendChild(node);
        deskIndex.set(dept.manager.id, node);
      }
      const staff = dept.staff;
      /* عدد الأعمدة بيتحسب من عدد الكراسي: لحد ٤ اتنين، وأكتر من كده تلاتة،
         عشان الكرسي الخامس ما ينزلش فوق اللي قبله */
      const cols = Math.max(1, Math.min(staff.length <= 4 ? 2 : 3, staff.length));
      const rows = Math.max(1, Math.ceil(staff.length / cols));
      const dw = cols >= 3 ? 70 : 78, dh = 44, gapX = cols >= 3 ? 12 : 18;
      staff.forEach((seat, i) => {
        const row = Math.floor(i / cols);
        const col = i % cols;
        const inRow = Math.min(cols, staff.length - row * cols);
        const x = zone.x + zone.w / 2 + (col - (inRow - 1) / 2) * (dw + gapX);
        const y = zone.y + zone.h * (0.58 + (rows > 1 ? row * (0.27 / (rows - 1)) : 0));
        const node = deskGroup(seat, x, y, dw, dh);
        g.appendChild(node);
        deskIndex.set(seat.id, node);
      });
    }
    svg.appendChild(g);
  });

  const paths = el("g", { class: "flow" });
  dedupHandoffs().slice(0, 3).forEach((h, i) => {
    if (!h.fromSeat || !h.toSeat) return;
    const a = L.zones.find((z) => z.id === h.fromSeat.dept);
    const b = L.zones.find((z) => z.id === h.toSeat.dept);
    if (!a || !b || a === b) return;
    const ax = a.x + a.w / 2, ay = a.y + a.h / 2, bx = b.x + b.w / 2, by = b.y + b.h / 2;
    const mx = (ax + bx) / 2 + (by - ay) * 0.16, my = (ay + by) / 2 - (bx - ax) * 0.16;
    paths.appendChild(el("path", {
      d: `M ${ax} ${ay} Q ${mx} ${my} ${bx} ${by}`,
      fill: "none", stroke: "#c9a96a", "stroke-opacity": 0.32 - i * 0.08,
      "stroke-width": 1.2, "stroke-dasharray": "5 8", class: "flowline",
    }));
  });
  svg.appendChild(paths);
}

function paintSelection() {
  deskIndex.forEach((node, id) => node.classList.toggle("on", id === selected));
}

/* ---------- السجل: حدث واحد لكل صف ---------- */
function dedupHandoffs() {
  /* نفس الحركة على أكتر من كرسي في نفس الدقيقة بتتجمع في سطر واحد */
  const map = new Map();
  const out = [];
  DATA.handoffs.forEach((h) => {
    const minute = String(h.at || "").slice(0, 16);
    const key = minute + "|" + h.label;
    const hit = map.get(key);
    if (hit) {
      const name = (h.toSeat && h.toSeat.name) || h.to;
      if (name && hit.names.indexOf(name) < 0) { hit.names.push(name); hit.count += 1; }
      return;
    }
    const item = Object.assign({}, h, {
      count: 1,
      names: [((h.toSeat && h.toSeat.name) || h.to)].filter(Boolean),
    });
    map.set(key, item);
    out.push(item);
  });
  return out;
}

/* ---------- لوحة الفريق ---------- */
function seatRow(seat) {
  const on = seat.id === selected;
  const row = document.createElement("div");
  row.className = "row" + (on ? " open" : "");
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "p" + (on ? " on" : "");
  btn.setAttribute("data-seat", seat.id);
  btn.innerHTML =
    '<span class="p-dot" style="background:' + seat.statusColor + '"></span>' +
    "<span class=\"p-main\"><b>" + D.esc(seat.name) + "</b><small>" + D.esc(seat.role) + "</small>" +
      (seat.providerLabel ? '<small class="p-prov">' + D.esc(seat.providerLabel) + "</small>" : "") +
      hrBadges(seat) + "</span>" +
    '<span class="p-meta"><em>' + D.esc(seat.statusLabel) + "</em>" +
      (seat.tokens ? D.num(seat.tokens) + " توكن" : "—") + "</span>";
  row.appendChild(btn);
  if (on) {
    const det = document.createElement("div");
    det.className = "p-detail";
    det.innerHTML =
      (seat.task ? '<p class="f-task">' + D.esc(seat.task) + "</p>" : "") +
      '<div class="f-nums">' +
        "<div><small>توكن</small><b>" + D.num(seat.tokens || 0) + "</b></div>" +
        "<div><small>المستوى</small><b>" + (seat.isManager ? "مدير" : seat.isHuman ? "مالك" : "موظف") + "</b></div>" +
        '<div class="wide"><small>الموديل</small><b>' + D.esc(seat.model || "—") + "</b></div>" +
        (seat.providerLabel
          ? "<div><small>المزود</small><b>" + D.esc(seat.providerLabel) + "</b></div>" +
            "<div><small>حالة المزود</small><b>" + D.esc(seat.providerStatusLabel || "—") + "</b></div>"
          : "") +
        hrDetail(seat) +
      "</div>" +
      '<div class="p-actions">' +
        '<button class="ask-btn" type="button" data-ask="' + D.esc(seat.id) + '">اسأله</button>' +
        (typeof canFire === "function" && canFire(seat)
          ? '<button class="fire-btn" type="button" data-fire="' + D.esc(seat.id) + '">شيل الكرسي</button>'
          : "") +
      "</div>";
    row.appendChild(det);
  }
  return row;
}

/* المزوّد الواقف: هل فحص النداء الحقيقي قال إنه فشل؟ وإيه السبب المختصر */
function provHealth(pid) {
  const rows = (DATA.health && DATA.health.providers) || {};
  return rows[pid] || null;
}
function provFailing(pid) {
  const row = provHealth(pid);
  return !!row && row.ok === false;
}
function provShortReason(pid) {
  const row = provHealth(pid) || {};
  if (row.kind === "busy") return "مزحوم مؤقتًا";
  const reason = String(row.reason || "");
  if (reason.indexOf("401") >= 0) return "٤٠١ مفتاح";
  if (reason.indexOf("429") >= 0) return "٤٢٩ سقف";
  return "مش بينفذ";
}


/* ---------- الموارد البشرية والمشاعر والتصعيد ---------- */
function hrBadges(seat) {
  const bits = [];
  if (seat.hr_tier === "star") bits.push('<span class="hr-badge star">⭐ نجم</span>');
  if (seat.probation) bits.push('<span class="hr-badge prob">تحت المراقبة</span>');
  if (seat.mood_label) bits.push('<span class="hr-badge mood">' + D.esc(seat.mood_label) + "</span>");
  if (seat.on_leave_until && seat.statusKey === "on_leave")
    bits.push('<span class="hr-badge leave">إجازة لحد ' + D.esc(seat.on_leave_until) + "</span>");
  return bits.length ? '<small class="hr-badges">' + bits.join("") + "</small>" : "";
}
function hrDetail(seat) {
  const cell = (label, val) => val === "" || val == null ? ""
    : "<div><small>" + label + "</small><b>" + D.esc(String(val)) + "</b></div>";
  const pay = seat.pay || {};
  return cell("الدرجة", seat.hr_score == null ? "" : seat.hr_score + (seat.tierLabel ? " · " + seat.tierLabel : ""))
    + cell("المزاج", seat.mood_label ? seat.mood_label + " (" + seat.mood + ")" : "")
    + cell("النوع", seat.genderLabel)
    + cell("صافي المرتب الاسمي", pay.net == null ? "" : D.num(pay.net) + " جنيه")
    + cell("الخصومات", pay.deductions_pct == null ? "" : pay.deductions_pct + "٪")
    + cell("حضور النهارده", seat.attendanceToday)
    + cell("الإجازة لحد", seat.on_leave_until)
    + cell("الشريك", seat.partner)
    + cell("الحيوان الأليف", seat.pet);
}
function renderHR() {
  const box = document.getElementById("hr");
  if (!box || !DATA) return;
  const hr = DATA.hr || {};
  const pay = DATA.payroll || {};
  const escOpen = (DATA.escalations || []).filter((e) => e.status === "open");
  const mood = hr.mood_distribution || {};
  const gc = hr.gender_counts || {};
  const names = (list) => (list || []).map((r) => D.esc(r.name) + " (" + r.score + ")").join(" · ") || "—";
  const card = (title, body) => '<div class="card"><div class="c-top"><b>' + title +
    '</b></div><p class="c-why">' + body + "</p></div>";
  let html = "";
  html += card("المزاج العام",
    ["متحمس", "سعيد", "عادي", "متضايق", "محبط"].map((k) =>
      k + " " + D.num(mood[k] || 0)).join(" · "));
  html += card("الموظفين", "ذكور " + D.num(gc.male || 0) + " · إناث " + D.num(gc.female || 0)
    + " · يوم التعارف: " + D.esc(hr.get_to_know_day || "الخميس"));
  html += card("النجوم ⭐", names(hr.stars));
  html += card("تحت المراقبة", names(hr.probation));
  if ((hr.low_mood || []).length)
    html += card("محبطين ومحتاجين دعم", hr.low_mood.map((id) => {
      const s = seatById(id); return D.esc(s ? s.name : id);
    }).join(" · "));
  if (pay.rows)
    html += card("كشف مرتبات " + D.esc(pay.month || ""),
      "صافي إجمالي " + D.num(pay.total_net) + " جنيه اسمي · خصومات "
      + D.num(pay.total_deducted) + " · " + D.num(pay.rows.length) + " موظف");
  html += card("التصعيدات المفتوحة (" + D.num(escOpen.length) + ")",
    escOpen.length ? escOpen.slice(0, 10).map((e) =>
      D.esc(e.seat_name || e.seat_id) + " ← " + D.esc(e.escalated_to_name || e.escalated_to)
      + ": " + D.esc(String(e.problem || "").slice(0, 90))).join("<br>")
      : "مفيش تصعيدات مفتوحة. أي عطل يرجع للمسؤول أو المختص وبيبان هنا.");
  const notices = (DATA.notices || []).slice(-8).reverse();
  if (notices.length)
    html += card("إعلانات ولائحة الشركة",
      notices.map((n) => D.esc(n.text || "")).join("<br><br>"));
  box.innerHTML = html;
}

/* أرقام كل قسم في نظرة واحدة: كام كرسي، كام جاهز، كام محتاج مفتاح، كام مش بيتشغل، ومزوّدينه */
function renderDeptSum(active) {
  const box = document.getElementById("dept-sum");
  if (!box) return;
  const rows = (DATA.depts || []).filter((d) => d.seats && d.seats.length).map((d) => {
    const mix = (d.provMix || []).map((p) => {
      const bad = provFailing(p.id);
      return '<span class="pm' + (bad ? " bad" : "") + '"' +
        (bad ? ' title="' + D.esc(provShortReason(p.id)) + '"' : "") + ">" +
        D.esc(p.name) + " " + D.num(p.n) + (bad ? " · " + D.esc(provShortReason(p.id)) : "") +
        "</span>";
    }).join("");
    const willMove = (d.provMix || []).some((p) => provFailing(p.id));
    return '<div class="dsum' + (d.id === active ? " on" : "") + '">' +
      '<div class="ds-top"><span class="ds-name"><i style="background:' + (d.color || "#79838f") +
        '"></i>' + D.esc(d.name) + (willMove
          ? ' <span class="ds-move" title="فيه كرسي مربوط بمزوّد واقف — الشغل هيتحول على مزوّد شغال أوتوماتيك">هيتحول</span>'
          : "") + '</span><b>' + D.num(d.seats.length) + " كرسي</b></div>" +
      '<div class="ds-nums">' +
        '<span class="ok">' + D.num(d.ready || 0) + " جاهز</span>" +
        '<span class="bad">' + D.num(d.needsKey || 0) + " محتاج مفتاح</span>" +
        '<span class="off">' + D.num(d.noApi || 0) + " مش بيتشغل</span>" +
      "</div>" +
      (mix ? '<div class="ds-prov">' + mix + "</div>" : "") +
    "</div>";
  }).join("");
  box.innerHTML = '<div class="eyebrow">أرقام الأقسام — الكراسي ومزوّديها</div>' + rows;
}

function renderTeam() {
  const dept = DATA.byId.get(activeDept);
  if (!dept) return;
  document.getElementById("dept-dot").style.background = dept.color;
  document.getElementById("dept-label").textContent = dept.name;
  document.getElementById("dept-sub").textContent =
    dept.seats.length + " كراسي · " + (dept.manager ? "المدير: " + dept.manager.name : "من غير مدير") +
    " · " + dept.working + " شغّال";

  renderDeptSum(dept.id);
  const team = document.getElementById("team");
  const seats = [].concat(dept.manager ? [dept.manager] : [], dept.staff);
  team.innerHTML = "";
  seats.forEach((seat) => team.appendChild(seatRow(seat)));
}

/* حالة آخر تشغيل بالعربي: الأسماء الخام (blocked/capped) ما تظهرش للمكتب */
const RUN_LABEL = {
  done: "خلّص",
  blocked: "موقوف على البوابة",
  capped: "واقف على سقف الكرسي",
  needs_human: "محتاج قرار",
  failed: "فشل",
  timeout: "خلص وقته",
  running: "شغّال",
};

function renderLog() {
  const flow = document.getElementById("flow");
  const list = dedupHandoffs().slice(0, 8);
  let html = "";
  const run = DATA.raw.last_run;
  if (run) {
    html += '<div class="run-card">' +
      '<div class="run-top"><b>آخر تشغيل</b><span class="chip ' + (run.status === "done" ? "ok" : "") + '">' +
        D.esc(RUN_LABEL[run.status] || run.status) + "</span></div>" +
      '<p class="run-req">' + D.esc(run.request || "") + "</p>" +
      '<div class="run-nums"><span>' + D.num(run.tokens || 0) + " توكن</span><span>" +
        D.clock(run.at) + "</span></div>" +
    "</div>";
  }
  html += list.map((h) => {
    const from = (h.fromSeat && h.fromSeat.name) || h.from;
    const to = h.names.length > 1
      ? h.names.slice(0, 2).join("، ") + (h.names.length > 2 ? " +" + D.num(h.names.length - 2) : "")
      : (h.names[0] || "");
    return '<div class="flow-item"><time>' + D.clock(h.at) + "</time>" +
      "<div><b>" + D.esc(h.label) + "</b><br>" +
      D.esc(from) + " ← " + D.esc(to) +
      (h.count > 1 ? ' <span class="tally">×' + D.num(h.count) + "</span>" : "") +
      "</div></div>";
  }).join("");
  if (!list.length) html += '<div class="empty">مفيش حركة لسه.</div>';
  flow.innerHTML = html;
}

/* ---------- المقترحات ---------- */
function propKey(title) {
  return String(title || "").replace(/[^\p{L}\p{N}]+/gu, "").toLowerCase();
}

/* نفس الاقتراح ما يظهرش مرتين، وأي حاجة موجودة أصلًا في الشركة بتتشال */
function cleanProposals(list) {
  const seats = (DATA.seats || []).map((s) => String(s.name || "").trim()).filter((n) => n.length >= 4);
  const model = String(((DATA.raw.settings || {}).model) || "").trim();
  const known = seats.concat(model ? [model] : []).map((x) => x.toLowerCase());
  const seen = new Set();
  const out = [];
  list.forEach((p) => {
    const key = propKey(p.title);
    if (!key || seen.has(key)) return;
    const title = String(p.title || "").toLowerCase();
    if (known.some((k) => k && title.indexOf(k) >= 0)) return;
    seen.add(key);
    out.push(p);
  });
  return out;
}

function renderProps() {
  const box = document.getElementById("props");
  const allProps = DATA.raw.proposals || [];
  const props = cleanProposals(allProps);
  const dropped = allProps.length - props.length;
  const reviews = DATA.raw.reviews || [];
  let html = "";
  if (reviews.length) {
    html += '<div class="eyebrow sub">المراجعة اليومية</div>';
    html += reviews.map((r) =>
      '<div class="card"><div class="c-top"><b>' + D.esc(r.title || "") + "</b>" +
        '<span class="chip">' + D.esc(r.status || "") + "</span></div>" +
        (r.why ? '<p class="c-why">' + D.esc(r.why) + "</p>" : "") + "</div>").join("");
  }
  html += '<div class="eyebrow sub">اقتراحات المحدّث · ' + D.num(props.length) + " اقتراح" +
    (dropped > 0 ? " (بعد شيل " + D.num(dropped) + " مكرر أو موجود)" : "") + "</div>";
  if (!props.length) {
    html += '<div class="empty">مفيش اقتراحات لسه. المحدّث بيدوّر مع كل طلب.</div>';
  } else {
    html += props.map((prop) => {
      const ok = prop.status === "معتمد للمراجعة";
      return '<div class="card"><div class="c-top"><b>' + D.esc(prop.title) + "</b>" +
        '<span class="chip ' + (ok ? "ok" : "") + '">' + D.esc(prop.status) + "</span></div>" +
        '<p class="c-why">' + D.esc(prop.why || "") + "</p>" +
        (prop.body ? '<p class="c-duty">' + D.esc(prop.body) + "</p>" : "") +
        '<div class="c-foot"><span>' + D.esc(prop.by || "") + "</span><span>" +
          D.relTime(prop.created_at) + "</span></div>" +
        (prop.owner_decision
          ? '<div class="c-foot"><span class="chip ' + (prop.owner_decision === "approved" ? "ok" : "bad") + '">' +
              (prop.owner_decision === "approved" ? "وافقت عليه" : "رفضته") + "</span><span>" +
              D.relTime(prop.decided_at) + "</span></div>"
          : '<div class="c-foot"><button class="decide ok" type="button" data-decide="approve" data-id="' +
              D.esc(prop.id) + '">وافق</button><button class="decide no" type="button" data-decide="reject" data-id="' +
              D.esc(prop.id) + '">ارفض</button></div>') +
        "</div>";
    }).join("");
  }
  html += '<div class="empty" style="text-align:start">المحدّث بيقترح من معرفة الموديل، مش من بحث حي على النت. ' +
    "أي اقتراح بيتوقف لحد ما محمد يوافق، والكود اللي يقترحه بيتراجع قبل ما يدخل الشركة.</div>";
  box.innerHTML = html;
  box.querySelectorAll("[data-decide]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (typeof window.decideProposal === "function") {
        window.decideProposal(btn.getAttribute("data-id"), btn.getAttribute("data-decide"), btn);
      }
    });
  });
}

/* ---------- الترشيحات ---------- */
async function loadCandidates() {
  try {
    const res = await fetch("../company/candidates.json", { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    const data = await res.json();
    CANDS = Array.isArray(data.candidates) ? data.candidates : [];
    CANDS_ERR = false;
    renderCandidates(data.generated_at);
  } catch (err) {
    CANDS = [];
    CANDS_ERR = true;
    renderCandidates(null);
  }
}

/* وظّف بضغطة: Issue جاهز، والووركفلو بيقرا رقم المرشح ويوظّفه ويقفل الطلب */
function candidateIssueURL(c) {
  const payload = { candidate: c.id, name: c.name, dept: c.dept };
  const marker = "<!-- recruit-request " + JSON.stringify(payload).replace(/--/g, "- -") + " -->";
  const lines = [
    "طلب توظيف جاهز من المكتب. راجع اللي تحت، وبعدين دوس Submit new issue وبس.",
    "",
    "**الكرسي:** " + c.name + (c.role ? " — " + c.role : ""),
    "**القسم:** " + (c.dept_name || c.dept),
    c.fills && c.fills.length ? "**بيسد:** " + c.fills.join("، ") : null,
    c.duty ? "**هيعمل إيه:** " + c.duty : null,
    c.reason ? "**ليه المكان ده:** " + c.reason : null,
    c.reports_to_name ? "**تحت مين:** " + c.reports_to_name : null,
    "",
    "---",
    marker,
  ].filter((line) => line !== null);
  return ISSUE_URL + "?title=" + encodeURIComponent("توظيف: " + c.name) +
    "&body=" + encodeURIComponent(lines.join("\n"));
}

function renderCandidates(generatedAt) {
  const box = document.getElementById("cands");
  const sub = document.getElementById("cands-sub");
  if (CANDS === null) { box.innerHTML = '<div class="empty">بنجيب الترشيحات…</div>'; return; }
  if (!CANDS.length) {
    sub.textContent = "المرشحين اللي بيسدّوا فجوة في الكراسي.";
    box.innerHTML = '<div class="empty">مفيش ترشيحات لسه. أول ما مسؤول التوظيف ينشر ترشيحات جديدة ' +
      'هتلاقيها هنا.</div>';
    return;
  }
  sub.textContent = CANDS.length + " مرشح" + (generatedAt ? " · " + D.relTime(generatedAt) : "") +
    " · كل واحد في القسم اللي بيسدّ فجوته.";
  box.innerHTML =
    '<div class="hint-box">دوس «وظّف» ← راجع اللي هيتوظّف ← <b>Submit new issue</b>. ' +
      "الووركفلو بيوظّف الكرسي ويرد على الطلب ويقفله لوحده.</div>" +
    '<div class="hint-box alt">طريق تاني: <b>Run workflow</b> واكتب رقم المرشح في خانة ' +
      "<b>candidate</b>.</div>" +
    CANDS.map((c) => {
      const dept = DATA.byId.get(c.dept);
      const color = dept ? dept.color : "#79838f";
      return '<div class="card cand">' +
        '<div class="c-top"><b>' + D.esc(c.name) + "</b>" +
          '<span class="chip dept" style="border-color:' + color + "66;background:" + color +
          '1a;color:' + color + '">' + D.esc(c.dept_name || c.dept) + "</span></div>" +
        (c.role ? '<div class="c-role">' + D.esc(c.role) + "</div>" : "") +
        '<p class="c-why">' + D.esc(c.reason || "") + "</p>" +
        (c.duty ? '<p class="c-duty">' + D.esc(c.duty) + "</p>" : "") +
        '<div class="c-foot">' +
          '<button class="hire" type="button" data-cand="' + D.esc(c.id) + '">وظّف</button>' +
          '<span class="cand-id">' + D.esc(c.id) + "</span>" +
        "</div></div>";
    }).join("");
  box.querySelectorAll(".hire").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-cand");
      const cand = CANDS.find((x) => x.id === id);
      if (cand && typeof window.hireCandidate === "function") {
        window.hireCandidate(btn.closest(".card"), cand);
      }
    });
  });
}

function copyId(id, btn) {
  const done = () => {
    btn.classList.add("done");
    const span = btn.querySelector("span");
    if (span) span.textContent = "اتنسخ";
    setTimeout(() => {
      btn.classList.remove("done");
      if (span) span.textContent = "انسخ";
    }, 1600);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(id).then(done, () => fallbackCopy(id, done));
  } else {
    fallbackCopy(id, done);
  }
}
function fallbackCopy(id, done) {
  const ta = document.createElement("textarea");
  ta.value = id;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand("copy"); done(); } catch (e) { /* المستخدم ينسخ بإيده */ }
  document.body.removeChild(ta);
}

/* ---------- الهيدر ---------- */
function renderHeader() {
  const c = DATA.counts;
  const items = [
    { v: c.working, l: "شغّال" },
    { v: c.idle, l: "واقف" },
    { v: D.num(DATA.totals.tokens_today), l: "توكن النهاردة" },
    { v: DATA.totals.tasks_done, l: "مهام خلّصت" },
  ];
  document.getElementById("metrics").innerHTML = items.map((i) =>
    '<div class="m"><b>' + i.v + "</b><small>" + i.l + "</small></div>").join("");

  const stamp = DATA.company.updated_at;
  document.getElementById("stamp").textContent = "آخر تحديث " + D.relTime(stamp);
  /* العنوان بيقول الحقيقة: كام مزوّد جاهز وكام كرسي، والتوزيع الفعلي — مش موديل واحد */
  const provs = (DATA.raw.providers || []).filter((p) => p.status === "ready" && !provFailing(p.id));
  const plan = DATA.raw.provider_plan || {};
  const nameOf = (pid) => {
    const p = (DATA.raw.providers || []).find((x) => x.id === pid);
    return (p && (p.name_ar || p.name)) || pid;
  };
  const mixMap = new Map();
  DATA.seats.forEach((s) => {
    if (s.kind === "human") return;
    const pid = plan[s.id] || s.provider;
    if (pid) mixMap.set(pid, (mixMap.get(pid) || 0) + 1);
  });
  const mix = Array.from(mixMap.entries()).sort((a, b) => b[1] - a[1]);
  document.getElementById("mode").textContent = DATA.counts.dry
    ? "وضع تجربة — بدون مفتاح"
    : D.num(provs.length) + " مزوّدين · " + D.num(DATA.counts.hired) + " كرسي";

  document.getElementById("sheet").innerHTML =
    '<span class="sheet-row"><span>المخطط الأرضي</span><b>' + DATA.depts.length + " قسم · " +
      DATA.seats.length + " كرسي</b></span>" +
    '<span class="sheet-row"><span>آخر تحديث</span><b>' + D.relTime(stamp) + " — " + D.clock(stamp) + "</b></span>" +
    '<span class="sheet-row"><span>الوضع</span><b>' + (DATA.counts.dry ? "تجربة · قوالب محلية" : "مباشر") + "</b></span>" +
    (mix.length ? '<span class="sheet-row"><span>التوزيع</span><b>' +
      mix.map(([pid, n]) => D.esc(nameOf(pid)) + " " + D.num(n)).join(" · ") + "</b></span>" : "");

  document.body.dataset.seats = String(DATA.seats.length);
}

/* ---------- التبويبات ---------- */
const PANES = { team: "pane-team", log: "pane-log", props: "pane-props", cands: "pane-cands", hr: "pane-hr", ctl: "pane-ctl" };

function switchTab(tab) {
  if (!PANES[tab]) tab = "team";
  document.querySelectorAll(".tab").forEach((node) => {
    const on = node.getAttribute("data-tab") === tab;
    node.classList.toggle("active", on);
    node.setAttribute("aria-selected", on ? "true" : "false");
  });
  Object.keys(PANES).forEach((k) => {
    document.getElementById(PANES[k]).hidden = k !== tab;
  });
  if (tab === "ctl" && typeof window.renderCtl === "function") window.renderCtl();
  if (tab === "hr") renderHR();
}

/* ---------- التحديد ---------- */
function select(seatId) {
  const seat = seatById(seatId);
  if (!seat) return;
  selected = seat.id;
  activeDept = seat.dept;
  paintSelection();
  renderTeam();
  if (window.innerWidth <= 900) {
    document.getElementById("rail").classList.add("open");
    document.body.classList.add("sheet-open");
  }
  const row = document.querySelector('#team .p.on');
  if (row && row.scrollIntoView) {
    try { row.scrollIntoView({ block: "nearest" }); } catch (e) { /* مش مهم */ }
  }
}

/* ---------- الربط ---------- */
function wire() {
  const stage = document.getElementById("stage");
  const tip = document.getElementById("tip");

  document.getElementById("plan").addEventListener("pointerover", (ev) => {
    if (ev.pointerType === "touch") return;
    const g = ev.target.closest && ev.target.closest(".desk");
    if (!g) { tip.hidden = true; return; }
    const seat = seatById(g.getAttribute("data-seat"));
    if (!seat) return;
    const r = stage.getBoundingClientRect();
    tip.innerHTML = "<b>" + D.esc(seat.name) + "</b> · " + D.esc(seat.statusLabel) +
      "<br><span>" + D.esc(seat.role) + "</span>";
    tip.hidden = false;
    tip.style.left = Math.max(70, Math.min(r.width - 70, ev.clientX - r.left)) + "px";
    tip.style.top = (ev.clientY - r.top - 14) + "px";
  });
  document.getElementById("plan").addEventListener("pointerleave", () => { tip.hidden = true; });
  document.getElementById("plan").addEventListener("click", (ev) => {
    const g = ev.target.closest && ev.target.closest(".desk");
    if (!g) return;
    switchTab("team");
    select(g.getAttribute("data-seat"));
  });

  document.querySelectorAll(".tab").forEach((node) => {
    node.addEventListener("click", () => switchTab(node.getAttribute("data-tab")));
  });

  document.getElementById("team").addEventListener("click", (ev) => {
    const ask = ev.target.closest("[data-ask]");
    if (ask) {
      ev.stopPropagation();
      const seat = seatById(ask.getAttribute("data-ask"));
      if (seat && typeof window.askSeat === "function") window.askSeat(seat);
      return;
    }
    const fire = ev.target.closest("[data-fire]");
    if (fire) {
      ev.stopPropagation();
      const seat = seatById(fire.getAttribute("data-fire"));
      if (seat && typeof window.fireSeat === "function") window.fireSeat(seat);
      return;
    }
    const b = ev.target.closest(".p");
    if (b) select(b.getAttribute("data-seat"));
  });

  /* زرار «اسأل» مربوط في control.js بس: ربطه هنا كمان كان بيبعت الطلب مرتين */

  const rail = document.getElementById("rail");
  const openSheet = () => { rail.classList.add("open"); document.body.classList.add("sheet-open"); };
  const closeSheet = () => { rail.classList.remove("open"); document.body.classList.remove("sheet-open"); };
  document.getElementById("panel-btn").addEventListener("click", openSheet);
  document.getElementById("sheet-close").addEventListener("click", closeSheet);
  window.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeSheet(); });

  let t = null;
  const relayout = () => {
    clearTimeout(t);
    t = setTimeout(() => { renderPlan(); paintSelection(); }, 120);
  };
  window.addEventListener("resize", relayout);
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(relayout);
    ro.observe(document.getElementById("stage"));
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(relayout);
  window.addEventListener("load", relayout);
}

/* ---------- التشغيل ---------- */
let lastSig = "";

function renderAll() {
  renderHeader();
  renderTeam();
  renderLog();
  renderProps();
  paintSelection();
}

async function poll() {
  try {
    const next = await D.load();
    const sig = JSON.stringify([next.company.updated_at, next.seats.map((s) => s.statusKey + s.tokens)]);
    const changed = sig !== lastSig;
    lastSig = sig;
    DATA = next;
    if (changed) {
      renderHeader();
      renderPlan();
      paintSelection();
      if (document.getElementById("pane-team").hidden === false) renderTeam();
      if (document.getElementById("pane-log").hidden === false) renderLog();
      if (document.getElementById("pane-props").hidden === false) renderProps();
      if (document.getElementById("pane-hr").hidden === false) renderHR();
    }
  } catch (err) { /* نسيب آخر نسخة معروضة */ }
}

async function boot() {
  DATA = await D.load();
  lastSig = JSON.stringify([DATA.company.updated_at, DATA.seats.map((s) => s.statusKey + s.tokens)]);
  const lastStep = (DATA.log.steps || []).slice(-1)[0];
  const seedSeat = lastStep && DATA.bySeat.get(lastStep.seat_id);
  selected = seedSeat ? seedSeat.id : (((DATA.byId.get("management") || {}).manager || {}).id || null);
  activeDept = seedSeat ? seedSeat.dept : "management";
  renderAll();
  renderPlan();
  renderCandidates(null);
  wire();
  const params = new URLSearchParams(location.search);
  if (params.get("panel") === "1") {
    document.getElementById("rail").classList.add("open");
    document.body.classList.add("sheet-open");
  }
  const deep = params.get("tab");
  switchTab(deep && PANES[deep] ? deep : "team");
  loadCandidates();
  setInterval(poll, 30000);
}

boot();

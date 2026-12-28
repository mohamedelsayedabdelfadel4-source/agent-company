"use strict";

/* ============================================================
   شركة محمد — واجهة المكتب
   بتقرا state.json من السيرفر المحلي كل ثانية ونص، وبتحدّث الرسم.
   ============================================================ */

const STATUS_META = {
  working: { label: "شغّال", color: "#22c55e" },
  waiting: { label: "مستني", color: "#f59e0b" },
  done: { label: "خلّص", color: "#3b82f6" },
  idle: { label: "موظف واقف", color: "#64748b" },
};
const UNHIRED_LABEL = "مش متوظف";
const GREY = "#334155";
const SAMPLE_REQUESTS = [
  "اكتب ٣ سكريبتات ريلز ١٥ ثانية لقالب فرح جديد، هوك في أول ٣ ثواني",
  "راجع صفحة القوالب على ٣٩٠ وقيس العدّاد والمسافة تحت النافبار",
  "قارن عرضنا بعروض المنافسين، وقول إيه الناقص في العرض",
  "اعمل خطة محتوى أسبوع لصفحة المشروع",
];

const view = {
  data: null,
  steps: [],
  candidates: [],
  proposals: [],
  busy: false,
  office: null,
  timer: null,
  tab: "team",
  modalSeat: null,
  panelSig: "",
  copyStore: new Map(),
  reviews: [],
};

const $ = (id) => document.getElementById(id);

/* ------------------------------------------------------------------ إضافة موظف

   المكتب صفحة ثابتة على جيت هب بيدجز: مفيش توكن فيها ومينفعش تكتب في الريبو.
   عشان كده الإضافة بتم من ووركفلو جوّه الريبو:
   - زرار «ضيف موظف» بيفتح صفحة التشغيل اليدوي (workflow_dispatch).
   - زرار «وظّف الكرسي ده» في اقتراح مسؤول التوظيف بيفتح Issue جاهز بالبيانات،
     والووركفلو بيقراه ويضيف الكرسي لما محمد يدوس Submit.
   الاتنين بيكتبوا الكرسي في company/seats_extra.json و state.json، فالمكتب
   بيلاقيه لوحده في التحديث اللي بعده. */

const REPO = "mohamedelsayedabdelfadel4-source/agent-company";
const HIRE_URL = "https://github.com/" + REPO + "/actions/workflows/hire.yml";
const FIRE_URL = "https://github.com/" + REPO + "/actions/workflows/fire.yml";
const ISSUE_URL = "https://github.com/" + REPO + "/issues/new";

function deptLabel(id) {
  const dept = ((view.data && view.data.departments) || []).find((d) => d.id === id);
  return dept ? dept.name : String(id || "");
}

function isHireItem(item) {
  if (!item) return false;
  return item.kind === "new_seat" || String(item.by || "").indexOf("التوظيف") >= 0;
}

function hireIssueURL(item) {
  const name = String(item.title || "").trim();
  const duty = String(item.duty || item.body || "").trim();
  const dept = String(item.dept || "").trim();
  const payload = {
    name: name,
    role: duty.slice(0, 70),
    dept: dept,
    duty: duty,
    proposal: String(item.id || ""),
    why: String(item.why || ""),
  };
  const marker = "<!-- hire-request " + JSON.stringify(payload).replace(/--/g, "- -") + " -->";
  const lines = [
    "طلب توظيف جاهز من المكتب. دوس Submit new issue وبس — البيانات اللي تحت الخط هي الطلب.",
    "",
    "**الكرسي:** " + name,
    dept ? "**القسم:** " + deptLabel(dept) : null,
    duty ? "**الوظيفة:** " + duty : null,
    item.why ? "**ليه:** " + item.why : null,
    "",
    "---",
    marker,
  ].filter((line) => line !== null);
  return ISSUE_URL + "?title=" + encodeURIComponent("توظيف: " + (name || "كرسي جديد")) +
    "&body=" + encodeURIComponent(lines.join("\n"));
}

function hireLinkHTML(item, label) {
  return '<a class="btn tiny primary" style="display:inline-block;text-decoration:none" href="' +
    esc(hireIssueURL(item)) + '" target="_blank" rel="noopener">' +
    esc(label || "وظّف الكرسي ده") + "</a>";
}

function openHireHelp() {
  openModal(
    "<h3>ضيف موظف جديد</h3>" +
    '<div class="m-sub">من غير كود، من الموبايل في ٣ لمسات. الكرسي بيظهر هنا لوحده بعد دقيقة.</div>' +
    '<div class="m-label">١ — افتح صفحة التوظيف</div>' +
    '<div class="m-task">دوس الزرار اللي تحت، وبعدين «Run workflow» (زرار أخضر على اليمين فوق).</div>' +
    '<div class="m-actions"><a class="btn primary" style="display:inline-block;text-decoration:none" href="' +
      HIRE_URL + '" target="_blank" rel="noopener">افتح صفحة التوظيف</a></div>' +
    '<div class="m-label">٢ — اكتب الكرسي</div>' +
    '<div class="m-task">الاسم، الدور في سطر، القسم من اللستة، والشغل بالتفصيل (بيعمل إيه وبيسلّم إيه). ' +
      "خانة «تحت مين» اختيارية: سيبها فاضية يبقى تحت مدير قسمه.</div>" +
    '<div class="m-label">٣ — دوس Run workflow</div>' +
    '<div class="m-task">استنى دقيقة وارجع للمكتب: المكتب الجديد هيبقى في قسمه، والعدّ زاد واحد. ' +
      "لو التشغيل طلع فيه خطأ أحمر، افتحه وشوف آخر سطر — بيقول ناقص إيه.</div>" +
    '<div class="m-label">شيل موظف</div>' +
    '<div class="m-task">نفس الطريقة من <a href="' + FIRE_URL + '" target="_blank" rel="noopener">صفحة الشيل</a>: ' +
      "اكتب اسم الكرسي أو رقمه. الكراسي الأساسية مش بتتشال من هنا.</div>" +
    '<div class="m-label">ملاحظة</div>' +
    '<div class="m-task">الووركفلو بيكتب الكرسي في الريبو ويعمل كوميت. مفيش أي توكن محفوظ في الصفحة دي.</div>'
  );
}

function fmtNum(n) {
  return new Intl.NumberFormat("en-US").format(Number(n) || 0);
}
function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit" });
}
function esc(value) {
  return String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
async function getJSON(url, options) {
  const res = await fetch(url, options);
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok) throw new Error(data.error || "خطأ في السيرفر (" + res.status + ")");
  return data;
}
/* ------------------------------------------------------------------ مصدر البيانات

   محليًا: السيرفر بيقدّم /api/state.
   على جيت هب بيدجز: مفيش سيرفر، فالصفحة بتقرا state.json الثابت اللي الأكشنز بتكتبه
   مع كل تشغيل، وبتسأل عليه لوحدها كل ٢٠ ثانية. */

let STATIC = false;
let POLL_MS = 1500;

async function fetchData() {
  if (!STATIC) {
    try {
      const [state, log] = await Promise.all([
        getJSON("/api/state"),
        getJSON("/api/log?limit=40"),
      ]);
      return [state, log];
    } catch (err) {
      STATIC = true;
      POLL_MS = 20000;
      enableStaticMode();
    }
  }
  // كسر الكاش: جيت هب بيدجز بيسيب state.json في كاش المتصفح ١٠ دقايق،
  // ومحمد مستني يشوف الكرسي الجديد بعد التوظيف على طول.
  const bust = "?t=" + Date.now();
  const state = await getJSON("../state.json" + bust);
  let log = {};
  try { log = await getJSON("../log.json" + bust); } catch (e) { log = {}; }
  return [state, log];
}

function enableStaticMode() {
  document.body.classList.add("static-mode");
  ["request", "run-btn", "demo-btn"].forEach((id) => {
    const node = $(id);
    if (node) node.hidden = true;
  });
  const inner = document.querySelector(".composer-inner");
  if (inner) inner.hidden = true;
  const note = $("static-note");
  if (note) note.hidden = false;
  if (view.office) view.office.autoRotate = true;
}

/* آخر تحديث: بنقوله بصراحة من غير تجميل. */
function arNum(n) {
  return Number(n).toLocaleString("ar-EG", { useGrouping: false });
}

function arPlural(n, one, two, few, many) {
  if (n === 1) return one;
  if (n === 2) return two;
  if (n >= 3 && n <= 10) return arNum(n) + " " + few;
  return arNum(n) + " " + many;
}

function arAgo(minutes) {
  if (minutes < 1) return "دلوقتي";
  if (minutes < 60) return "قبل " + arPlural(minutes, "دقيقة", "دقيقتين", "دقايق", "دقيقة");
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return "قبل " + arPlural(hours, "ساعة", "ساعتين", "ساعات", "ساعة");
  const days = Math.floor(hours / 24);
  return "قبل " + arPlural(days, "يوم", "يومين", "أيام", "يوم");
}

function arClock(date) {
  return date.toLocaleString("ar-EG", {
    day: "numeric", month: "long", hour: "2-digit", minute: "2-digit",
  });
}

function renderUpdated(state) {
  const node = $("updated-line");
  if (!node) return;
  const iso = (state.company && state.company.updated_at) || "";
  const date = new Date(iso);
  if (!iso || isNaN(date.getTime())) {
    node.textContent = "آخر تحديث: مش معروف";
    return;
  }
  const minutes = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000));
  const text = "آخر تحديث للحالة: " + arAgo(minutes) + " — " + arClock(date);
  node.textContent = STATIC
    ? text + " (الشركة بتشتغل على جيت هب كل ٥ دقايق، والصفحة بتسأل لوحدها كل ٢٠ ثانية)"
    : text;
  node.classList.toggle("stale", minutes >= 90);
}

function loadThree() {
  return new Promise((resolve, reject) => {
    if (window.THREE) return resolve();
    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js";
    script.onload = () => (window.THREE ? resolve() : reject(new Error("مكتبة الرسم مش موجودة")));
    script.onerror = () => reject(new Error("فشل تحميل مكتبة الرسم"));
    document.head.appendChild(script);
  });
}

/* ------------------------------------------------------------------ تشغيل */

async function boot() {
  try {
    const [state, log] = await fetchData();
    applyState(state);
    applyLog(log);
    $("app").hidden = false;
    try {
      await loadThree();
      view.office = createOffice(state);
      applyOfficeState(state);
    } catch (err) {
      console.error(err);
      $("webgl-warn").classList.remove("hidden");
    }
    $("boot").classList.add("hidden");
    renderAll();
    const params = new URLSearchParams(location.search);
    const deepTab = params.get("tab");
    if (deepTab) switchTab(deepTab);
    const deepSeat = params.get("seat");
    if (deepSeat) openSeatPanel(deepSeat);
    renderUpdated(state);
    view.timer = setInterval(poll, POLL_MS);
  } catch (err) {
    $("boot").innerHTML = '<div class="boot-card"><p>مش قادر أوصل للسيرفر.<br>' +
      esc(err.message) + "</p></div>";
  }
}

async function poll() {
  try {
    const [state, log] = await fetchData();
    applyState(state);
    applyLog(log);
    applyOfficeState(state);
    renderAll();
    renderUpdated(state);
    if (view.modalSeat) refreshSeatPanel(true);
  } catch (err) {
    setStatus(STATIC ? "مش قادر أقرا ملف الحالة… جرّب تحدّث الصفحة." : "السيرفر مش بيرد… جرّب تحدّث الصفحة.");
  }
}

function applyState(state) {
  view.data = state;
  view.busy = !!(state.totals && state.totals.running);
}

function applyLog(log) {
  view.steps = log.steps || [];
  view.candidates = log.candidates || [];
  view.proposals = log.proposals || [];
  view.reviews = log.reviews || [];
}

/* ================================================================
   المكتب: غرفة واحدة كبيرة، حيطة ورا وحيطة شمال، مكاتب في بلوكات
   ================================================================ */

const ROOM = { x0: -26, x1: 26, z0: -18, z1: 8.8, wall: 4.2 };

// مكان كل قسم في المكتب (بلوك أرضي)
// ١١ قسم على ٣ صفوف: ٤ + ٤ + ٣
const BLOCKS = {
  // الصف الأول (ورا)
  design: { x: -19.5, z: -13, w: 12, d: 7 },
  engineering: { x: -6.5, z: -13, w: 12, d: 7 },
  media: { x: 6.5, z: -13, w: 12, d: 7 },
  qa: { x: 19.5, z: -13, w: 12, d: 7 },
  // الصف التاني
  marketing: { x: -19.5, z: -4.5, w: 12, d: 7 },
  research: { x: -6.5, z: -4.5, w: 12, d: 7 },
  management: { x: 6.5, z: -4.5, w: 12, d: 7 },
  sales: { x: 19.5, z: -4.5, w: 12, d: 7 },
  // الصف التالت (قصاد الباب)
  support: { x: -13, z: 4, w: 12, d: 7 },
  finance: { x: 0, z: 4, w: 12, d: 7 },
  product: { x: 13, z: 4, w: 12, d: 7 },
};

const AISLES = [-8.7, -0.3];

function createOffice(state) {
  const canvas = $("office");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x070b12, 1);
  if ("outputColorSpace" in renderer) renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x070b12, 90, 165);

  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 500);
  const target = new THREE.Vector3(0, 1.1, -4);
  const orbit = { radius: 62, theta: 0.62, phi: 0.95 };

  const office = {
    scene, camera, renderer, orbit, target, seats: new Map(), pickables: [],
    clock: new THREE.Clock(), autoRotate: true, lastInteract: 0, canvas,
    labels: null, labelNodes: new Map(), deptNodes: new Map(), dogs: [], trips: [],
    lastHandoffId: null, width: 0, height: 0,
  };

  // إضاءة
  scene.add(new THREE.HemisphereLight(0xa6bcff, 0x0d1526, 1.3));
  scene.add(new THREE.AmbientLight(0xffffff, 0.46));
  const key = new THREE.DirectionalLight(0xffffff, 1.75);
  key.position.set(16, 40, 26);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x6f5cff, 0.7);
  fill.position.set(-30, 18, -10);
  scene.add(fill);

  buildRoom(office);
  buildBlocks(office, state);
  buildSeats(office, state);
  buildProps(office);
  buildDogs(office);
  buildLabels(office, state);

  office.bounds = new THREE.Box3(
    new THREE.Vector3(ROOM.x0 - 0.6, 0, ROOM.z0 - 0.6),
    new THREE.Vector3(ROOM.x1 + 0.6, 2.35, ROOM.z1 + 0.6)
  );

  fitCamera(office);
  setupControls(office);
  window.addEventListener("resize", () => fitCamera(office));

  const animate = () => {
    office.raf = requestAnimationFrame(animate);
    animateSeats(office);
    animateDogs(office);
    const now = performance.now();
    stepCamera(office);
    if (office.autoRotate && !office.camTween && now - office.lastInteract > 6000) {
      office.orbit.theta += 0.0006;
    }
    updateCamera(office);
    updateLabels(office);
    office.renderer.render(office.scene, office.camera);
  };
  animate();
  return office;
}

/* ------------------------------------------------------------------ الغرفة */

function mat(color, extra) {
  const m = new THREE.MeshStandardMaterial(Object.assign({ color, roughness: 0.65, metalness: 0.25 }, extra || {}));
  m.userData.baseColor = m.color.getHex();
  return m;
}
function box(w, h, d, material) {
  return new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
}

function buildRoom(office) {
  const scene = office.scene;
  const width = ROOM.x1 - ROOM.x0;
  const depth = ROOM.z1 - ROOM.z0;
  const cx = (ROOM.x0 + ROOM.x1) / 2;
  const cz = (ROOM.z0 + ROOM.z1) / 2;

  // أرضية المكتب
  const floor = new THREE.Mesh(
    new THREE.BoxGeometry(width + 1.2, 0.5, depth + 1.2),
    new THREE.MeshStandardMaterial({ color: 0x27344a, roughness: 0.88, metalness: 0.12 })
  );
  floor.position.set(cx, -0.25, cz);
  scene.add(floor);

  // ممرّين بين الصفوف
  AISLES.forEach((z) => {
    const aisle = new THREE.Mesh(
      new THREE.BoxGeometry(50, 0.06, 2.6),
      new THREE.MeshStandardMaterial({ color: 0x31497a, roughness: 0.95 })
    );
    aisle.position.set(0, 0.03, z);
    scene.add(aisle);
  });

  // الحيطان: ورا (z0) وشمال (x0)
  const wallMat = new THREE.MeshStandardMaterial({ color: 0x141b2b, roughness: 0.92, metalness: 0.08 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x0d1420, roughness: 0.8 });

  const backWall = box(width + 1.2, ROOM.wall, 0.5, wallMat);
  backWall.position.set(cx, ROOM.wall / 2, ROOM.z0 - 0.25);
  scene.add(backWall);

  const leftWall = box(0.5, ROOM.wall, depth + 1.2, wallMat);
  leftWall.position.set(ROOM.x0 - 0.25, ROOM.wall / 2, cz);
  scene.add(leftWall);

  const backTrim = box(width + 1.2, 0.22, 0.12, trimMat);
  backTrim.position.set(cx, 0.11, ROOM.z0 + 0.06);
  scene.add(backTrim);
  const leftTrim = box(0.12, 0.22, depth + 1.2, trimMat);
  leftTrim.position.set(ROOM.x0 + 0.06, 0.11, cz);
  scene.add(leftTrim);

  // شاشات على الحيطة اللي ورا
  const screenMat = new THREE.MeshStandardMaterial({
    color: 0x0b1626, emissive: 0x2b6cff, emissiveIntensity: 0.55, roughness: 0.4, metalness: 0.2,
  });
  const frameMat = mat(0x0c1119, { roughness: 0.6, metalness: 0.4 });
  [-17, -6, 6, 17].forEach((x, i) => {
    const frame = box(4.4, 2.5, 0.14, frameMat);
    frame.position.set(x, 2.6, ROOM.z0 + 0.16);
    scene.add(frame);
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(4.0, 2.15), screenMat.clone());
    panel.material.emissiveIntensity = 0.35 + i * 0.06;
    panel.position.set(x, 2.6, ROOM.z0 + 0.25);
    scene.add(panel);
    const glow = new THREE.PointLight(0x3f7bff, 6, 12, 2);
    glow.position.set(x, 2.4, ROOM.z0 + 1.4);
    scene.add(glow);
  });

  // رفوف كتب على الحيطة الشمال
  [ROOM.z0 + 4.5, ROOM.z0 + 9.5].forEach((z) => {
    const shelf = box(0.45, 3.0, 3.2, mat(0x1a2233, { roughness: 0.8 }));
    shelf.position.set(ROOM.x0 + 0.35, 1.5, z);
    scene.add(shelf);
    for (let i = 0; i < 5; i += 1) {
      const bookMat = mat([0x8b7cff, 0x3fb6ff, 0xffb020, 0x22d3a5, 0xff6bb5][i], { roughness: 0.8 });
      const book = box(0.3, 0.42, 0.42, bookMat);
      book.position.set(ROOM.x0 + 0.62, 0.5 + (i % 3) * 0.75, z - 1.1 + i * 0.55);
      scene.add(book);
    }
  });
}

/* ------------------------------------------------------------------ بلوكات الأقسام */

function buildBlocks(office, state) {
  const departments = state.departments || [];
  office.blocks = [];
  departments.forEach((dept) => {
    const rect = BLOCKS[dept.id];
    if (!rect) return;
    const color = new THREE.Color(dept.color);

    const pad = new THREE.Mesh(
      new THREE.BoxGeometry(rect.w, 0.05, rect.d),
      new THREE.MeshStandardMaterial({
        color: color.getHex(), transparent: true, opacity: 0.14,
        emissive: color.getHex(), emissiveIntensity: 0.22, roughness: 0.95,
      })
    );
    pad.position.set(rect.x, 0.055, rect.z);
    office.scene.add(pad);

    const edge = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(rect.w, 0.06, rect.d)),
      new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.5 })
    );
    edge.position.set(rect.x, 0.06, rect.z);
    office.scene.add(edge);

    office.blocks.push(Object.assign({ dept }, rect));
  });
}

/* ------------------------------------------------------------------ الكراسي */

function layoutSeats(rect, count) {
  const rows = count <= 3 ? 1 : 2;
  const cols = Math.ceil(count / rows);
  const dx = Math.min(4.3, (rect.w - 1.8) / Math.max(1, cols));
  const dz = Math.min(3.9, (rect.d - 1.6) / Math.max(1, rows));
  const spots = [];
  for (let i = 0; i < count; i += 1) {
    const row = Math.floor(i / cols);
    const inRow = Math.min(cols, count - row * cols);
    const col = i % cols;
    spots.push({
      x: rect.x + (col - (inRow - 1) / 2) * dx,
      z: rect.z + (row - (rows - 1) / 2) * dz + 0.55,
      row,
    });
  }
  return spots;
}

function buildSeats(office, state) {
  const byDept = {};
  (state.seats || []).forEach((seat) => {
    if (!byDept[seat.dept]) byDept[seat.dept] = [];
    byDept[seat.dept].push(seat);
  });

  office.blocks.forEach((block) => {
    const seats = byDept[block.dept.id] || [];
    if (!seats.length) return;
    // المدير قصاد القسم في المقدمة، وموظفينه في صفوف وراه.
    const managers = seats.filter((seat) => seat.manager);
    const staff = seats.filter((seat) => !seat.manager);
    managers.forEach((seat, i) => {
      const x = block.x + (i - (managers.length - 1) / 2) * 4.6;
      const z = block.z + block.d / 2 - 1.35;
      office.seats.set(seat.id, buildDesk(office, seat, x, z, block.dept.color, 0));
    });
    if (staff.length) {
      const staffRect = { x: block.x, z: block.z - 1.05, w: block.w, d: block.d - 2.5 };
      const spots = layoutSeats(staffRect, staff.length);
      staff.forEach((seat, i) => {
        const spot = spots[i];
        office.seats.set(seat.id, buildDesk(office, seat, spot.x, spot.z, block.dept.color, spot.row));
      });
    }
  });
}

function buildDesk(office, seat, x, z, deptColor, row) {
  const group = new THREE.Group();
  group.position.set(x, 0, z);
  office.scene.add(group);

  const color = new THREE.Color(deptColor);
  const isHuman = seat.kind === "human";
  const isManager = seat.manager === true;
  const deskW = isHuman ? 2.4 : (isManager ? 2.45 : 2.05);

  const woodMat = mat(isHuman ? 0x3b3152 : 0x2a3a52, { roughness: 0.7, metalness: 0.22 });
  const metalMat = mat(0x3d4c63, { roughness: 0.45, metalness: 0.6 });
  const accentMat = mat(color.getHex(), { emissive: color.getHex(), emissiveIntensity: 0.5, roughness: 0.4 });

  const top = box(deskW, 0.1, 1.1, woodMat);
  top.position.y = 0.75;
  group.add(top);

  if (isManager) {
    const plate = box(deskW * 0.62, 0.05, 0.16, mat(0xd9c27a, { roughness: 0.5, metalness: 0.35 }));
    plate.position.set(0, 0.83, -0.42);
    group.add(plate);
    const post = box(0.06, 0.3, 0.06, metalMat);
    post.position.set(0, 0.92, -0.42);
    group.add(post);
  }
  const strip = box(deskW - 0.12, 0.035, 0.05, accentMat);
  strip.position.set(0, 0.735, 0.56);
  group.add(strip);

  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => {
    const leg = box(0.08, 0.72, 0.08, metalMat);
    leg.position.set(sx * (deskW / 2 - 0.12), 0.36, sz * 0.45);
    group.add(leg);
  });

  const stand = box(0.09, 0.26, 0.09, metalMat);
  stand.position.set(0, 0.9, 0.26);
  group.add(stand);
  const bezel = box(0.95, 0.56, 0.05, mat(0x18202f, { roughness: 0.5, metalness: 0.5 }));
  bezel.position.set(0, 1.17, 0.28);
  bezel.rotation.x = -0.07;
  group.add(bezel);
  const screenMat = new THREE.MeshStandardMaterial({
    color: 0x0a1622, emissive: color.getHex(), emissiveIntensity: 0.2, roughness: 0.35, metalness: 0.1,
  });
  screenMat.userData.baseColor = screenMat.color.getHex();
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.84, 0.45), screenMat);
  screen.position.set(0, 1.17, 0.308);
  screen.rotation.x = -0.07;
  group.add(screen);

  const keyboard = box(0.68, 0.03, 0.22, mat(0x33405a, { roughness: 0.8 }));
  keyboard.position.set(0, 0.82, 0.0);
  group.add(keyboard);

  const chairSeat = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.28, 0.09, 18), mat(0x2b3a4f));
  chairSeat.position.set(0, 0.5, -0.76);
  group.add(chairSeat);
  const chairBack = box(0.52, 0.6, 0.08, mat(0x2b3a4f));
  chairBack.position.set(0, 0.86, -1.02);
  group.add(chairBack);

  const avatar = new THREE.Group();
  avatar.position.set(0, 0, -0.98);
  const bodyMat = mat(color.getHex(), { roughness: 0.55, metalness: 0.15 });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.23, 0.3, 0.64, 20), bodyMat);
  body.position.y = 1.02;
  avatar.add(body);
  const headMat = mat(0xe6d3bd, { roughness: 0.85, metalness: 0.05 });
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.19, 20, 16), headMat);
  head.position.y = 1.5;
  avatar.add(head);
  if (isHuman) {
    const halo = new THREE.Mesh(
      new THREE.TorusGeometry(0.3, 0.015, 8, 32),
      new THREE.MeshBasicMaterial({ color: 0xf5d98b, transparent: true, opacity: 0.85 })
    );
    halo.position.y = 1.87;
    halo.rotation.x = Math.PI / 2;
    avatar.add(halo);
  }
  group.add(avatar);

  const ringMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(GREY), transparent: true, opacity: 0.9 });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.52, 0.035, 8, 40), ringMat);
  ring.rotation.x = -Math.PI / 2;
  ring.position.set(0, 0.03, -0.98);
  group.add(ring);

  const desk = {
    seat, group, ring, ringMat, screenMat, accentMat, body, bodyMat, head, avatar,
    phase: Math.random() * Math.PI * 2,
    labelAnchor: new THREE.Vector3(x, 2.0 + (row ? 0.72 : 0) + (isManager ? 0.5 : 0),
                                    z - (isManager ? 1.5 : 0.98)),
  };

  [top, bezel, screen, body, head, chairSeat, chairBack].forEach((mesh) => {
    mesh.userData.seatId = seat.id;
    office.pickables.push(mesh);
  });

  styleHired(desk);
  return desk;
}

// الكرسي الغير متعيّن: نفس المكتب بالظبط، بس مطفي ورمادي
function styleHired(desk) {
  const hired = desk.seat.hired !== false;
  const grey = new THREE.Color(0x5a6478);
  desk.group.traverse((obj) => {
    if (!obj.material) return;
    const material = obj.material;
    const base = material.userData && material.userData.baseColor;
    if (typeof base === "number") {
      const c = new THREE.Color(base);
      material.color.copy(hired ? c : c.clone().lerp(grey, 0.78));
    }
    if ("emissiveIntensity" in material && !hired) material.emissiveIntensity = 0.02;
  });
}

/* ------------------------------------------------------------------ حاجات المكتب */

function buildProps(office) {
  const scene = office.scene;

  const plantAt = (x, z, scale) => {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.26, 0.5, 14), mat(0x2a3446, { roughness: 0.9 }));
    pot.position.y = 0.25;
    g.add(pot);
    const leafMat = mat(0x2f8f5b, { roughness: 0.85 });
    [[0, 0.85, 0, 0.5], [0.22, 1.15, 0.1, 0.36], [-0.2, 1.05, -0.12, 0.32]].forEach(([px, py, pz, r]) => {
      const leaf = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 0), leafMat);
      leaf.position.set(px, py, pz);
      g.add(leaf);
    });
    g.scale.setScalar(scale || 1);
    scene.add(g);
  };
  [[-24.6, 8.1, 1.15], [24.6, 8.0, 1.1], [-3.2, 8.2, 0.95], [7.4, 8.1, 1.0],
    [24.4, -17.2, 1.0], [-24.4, -17.3, 0.95]].forEach(([x, z, s]) => plantAt(x, z, s));

  // كنب في الركن الأمامي
  const sofaMat = mat(0x2c3c60, { roughness: 0.85 });
  const makeSofa = (x, z, rotY, w) => {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.rotation.y = rotY;
    const base = box(w, 0.42, 1.05, sofaMat);
    base.position.y = 0.34;
    g.add(base);
    const back = box(w, 0.55, 0.22, sofaMat);
    back.position.set(0, 0.7, -0.42);
    g.add(back);
    [-1, 1].forEach((s) => {
      const arm = box(0.22, 0.5, 1.05, sofaMat);
      arm.position.set(s * (w / 2 - 0.11), 0.5, 0);
      g.add(arm);
    });
    scene.add(g);
  };
  makeSofa(-17, 7.9, 0, 3.4);
  makeSofa(-17, 8.5, Math.PI, 3.4);
  const table = box(2.0, 0.12, 1.1, mat(0x1f2a3d, { roughness: 0.6, metalness: 0.3 }));
  table.position.set(-17, 0.44, 8.2);
  scene.add(table);
  [-0.6, 0, 0.6].forEach((dx) => {
    const leg = box(0.08, 0.42, 0.08, mat(0x33405a));
    leg.position.set(-17 + dx, 0.22, 8.2);
    scene.add(leg);
  });

  // طاولة اجتماعات صغيرة قصاد الإدارة
  const meet = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 0.1, 26), mat(0x24314a, { roughness: 0.6 }));
  meet.position.set(20.5, 0.76, 8.1);
  scene.add(meet);
  const meetLeg = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.26, 0.72, 14), mat(0x33405a));
  meetLeg.position.set(20.5, 0.36, 8.1);
  scene.add(meetLeg);
}

/* ------------------------------------------------------------------ لوحات الأسماء */

function buildLabels(office, state) {
  const layer = document.createElement("div");
  layer.className = "label-layer";
  office.canvas.parentElement.appendChild(layer);
  office.labels = layer;

  (state.departments || []).forEach((dept) => {
    const rect = BLOCKS[dept.id];
    if (!rect) return;
    const node = document.createElement("div");
    node.className = "dept-label";
    node.textContent = dept.name;
    node.style.color = dept.color;
    node.style.borderColor = dept.color + "55";
    layer.appendChild(node);
    office.deptNodes.set(dept.id, { node, anchor: new THREE.Vector3(rect.x - rect.w / 2 + 1.5, 0.1, rect.z + rect.d / 2 + 0.5) });
  });

  (state.seats || []).forEach((seat) => {
    const desk = office.seats.get(seat.id);
    if (!desk) return;
    const node = document.createElement("div");
    node.className = "desk-label";
    node.innerHTML = '<i></i><span>' + esc(seat.name) + "</span>";
    layer.appendChild(node);
    office.labelNodes.set(seat.id, { node, dot: node.querySelector("i"), desk });
  });
}

const _v = new THREE.Vector3();

function project(office, point) {
  _v.copy(point).project(office.camera);
  return {
    x: (_v.x * 0.5 + 0.5) * office.width,
    y: (-_v.y * 0.5 + 0.5) * office.height,
    visible: _v.z < 1 && Math.abs(_v.x) < 1.15 && Math.abs(_v.y) < 1.15,
  };
}

function updateLabels(office) {
  if (!office.labels) return;
  const small = office.width < 720;
  const close = office.orbit.radius < 40;
  office.labelNodes.forEach((entry, seatId) => {
    const seat = (office.seatById && office.seatById.get(seatId)) || entry.desk.seat;
    const p = project(office, entry.desk.labelAnchor);
    const hired = seat.hired !== false;
    // ٣٦ كرسي على مساحة واحدة = زحمة. اللافتة بتظهر للشغّالين وللبشريين،
    // وللكل لما تقرّب الكاميرا.
    const busy = seat.kind === "human" || seat.manager === true
      || ["working", "waiting", "done"].includes(seat.status);
    const hide = !p.visible || (small && !hired) || (!busy && !close);
    entry.node.style.display = hide ? "none" : "";
    if (hide) return;
    entry.node.style.transform = "translate(-50%,-100%) translate(" + p.x.toFixed(1) + "px," + p.y.toFixed(1) + "px)";
    entry.node.classList.toggle("off", !hired);
    entry.dot.style.background = hired ? statusColor(seat) : "#475569";
  });
  office.deptNodes.forEach((entry) => {
    const p = project(office, entry.anchor);
    entry.node.style.display = p.visible && !close ? "" : "none";
    if (!p.visible) return;
    entry.node.style.transform = "translate(-50%,-50%) translate(" + p.x.toFixed(1) + "px," + p.y.toFixed(1) + "px)";
  });
}

/* ------------------------------------------------------------------ تحديث الحالة */

function applyOfficeState(state) {
  const office = view.office;
  if (!office || !state) return;
  office.seatById = new Map((state.seats || []).map((s) => [s.id, s]));
  (state.seats || []).forEach((seat) => {
    const desk = office.seats.get(seat.id);
    if (!desk) return;
    desk.seat = seat;
    const status = seat.hired === false ? "unhired" : (seat.status || "idle");
    const meta = STATUS_META[status];
    const color = meta ? meta.color : GREY;
    desk.ringMat.color.set(color);
    desk.ringMat.opacity = status === "working" ? 1 : 0.7;
    const glow = status === "working" ? 0.95 : status === "waiting" ? 0.5 : status === "done" ? 0.4 : 0.18;
    desk.screenMat.emissiveIntensity = seat.hired === false ? 0.02 : glow;
    desk.screenMat.emissive.set(color);
    desk.accentMat.emissiveIntensity = seat.hired === false ? 0.05 : 0.5;
  });
  queueHandoffTrips(office, state.handoffs || []);
}

function animateSeats(office) {
  const t = office.clock.getElapsedTime();
  office.seats.forEach((desk) => {
    const status = desk.seat.hired === false ? "unhired" : desk.seat.status;
    if (status === "working") {
      desk.avatar.position.y = Math.sin(t * 3.4 + desk.phase) * 0.035;
      desk.body.rotation.z = Math.sin(t * 1.7 + desk.phase) * 0.04;
      const pulse = 1 + Math.sin(t * 3.4 + desk.phase) * 0.07;
      desk.ring.scale.set(pulse, pulse, pulse);
    } else if (status === "waiting") {
      const pulse = 1 + Math.sin(t * 1.8 + desk.phase) * 0.045;
      desk.ring.scale.set(pulse, pulse, pulse);
      desk.avatar.position.y *= 0.9;
    } else {
      desk.avatar.position.y *= 0.9;
      desk.body.rotation.z *= 0.9;
      desk.ring.scale.set(1, 1, 1);
    }
  });
}

/* ------------------------------------------------------------------ الكاميرا */

function fitCamera(office) {
  const parent = office.canvas.parentElement;
  const width = Math.max(320, parent.clientWidth);
  const height = Math.max(240, parent.clientHeight);
  office.width = width;
  office.height = height;
  office.renderer.setSize(width, height, false);
  office.camera.aspect = width / height;
  office.camera.updateProjectionMatrix();
  // على الموبايل (شاشة طويلة) بنلف الكاميرا تشوف طول المكتب بدل عرضه
  if (office.camera.aspect < 0.82) {
    office.orbit.theta = 1.45;
    office.orbit.phi = 0.8;
  } else {
    office.orbit.theta = 0.62;
    office.orbit.phi = 0.95;
  }
  office.target.set(0, 1.1, -3);
  fitRadius(office);
  // على الموبايل بنقرّب شوية: المكتب أهم من حواف الأرضية
  if (office.camera.aspect < 0.82) {
    office.orbit.radius *= 0.86;
    office.maxRadius = office.orbit.radius * 1.9;
  }
  office.base = {
    radius: office.orbit.radius,
    theta: office.orbit.theta,
    phi: office.orbit.phi,
    target: office.target.clone(),
  };
}

function fitRadius(office) {
  const b = office.bounds;
  const corners = [];
  [b.min.x, b.max.x].forEach((x) => {
    [b.min.y, b.max.y].forEach((y) => {
      [b.min.z, b.max.z].forEach((z) => corners.push(new THREE.Vector3(x, y, z)));
    });
  });
  let radius = 24;
  for (let i = 0; i < 80; i += 1) {
    office.orbit.radius = radius;
    updateCamera(office);
    office.camera.updateMatrixWorld(true);
    let fits = true;
    for (const corner of corners) {
      const p = corner.clone().project(office.camera);
      if (Math.abs(p.x) > 0.995 || Math.abs(p.y) > 0.985 || p.z > 1) { fits = false; break; }
    }
    if (fits) break;
    radius *= 1.04;
  }
  office.orbit.radius = radius;
  office.maxRadius = radius * 1.6;
  centerScene(office);
  // بعد التوسيط بنعيد الضبط مرة كمان
  radius = office.orbit.radius;
  for (let i = 0; i < 40; i += 1) {
    office.orbit.radius = radius;
    updateCamera(office);
    office.camera.updateMatrixWorld(true);
    let fits = true;
    for (const corner of corners) {
      const p = corner.clone().project(office.camera);
      if (Math.abs(p.x) > 0.995 || Math.abs(p.y) > 0.985 || p.z > 1) { fits = false; break; }
    }
    if (fits) break;
    radius *= 1.04;
  }
  office.orbit.radius = radius;
  office.maxRadius = radius * 1.6;
}

// بيوسّط المكتب في الكادر بدل ما يفضل طالع فوق
function centerScene(office) {
  const b = office.bounds;
  const corners = [];
  [b.min.x, b.max.x].forEach((x) => {
    [b.min.y, b.max.y].forEach((y) => {
      [b.min.z, b.max.z].forEach((z) => corners.push(new THREE.Vector3(x, y, z)));
    });
  });
  for (let pass = 0; pass < 3; pass += 1) {
    updateCamera(office);
    office.camera.updateMatrixWorld(true);
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    corners.forEach((corner) => {
      const p = corner.clone().project(office.camera);
      minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
      minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
    });
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const halfH = Math.tan((office.camera.fov * Math.PI) / 360) * office.orbit.radius;
    const halfW = halfH * office.camera.aspect;
    const right = new THREE.Vector3(Math.cos(office.orbit.theta), 0, -Math.sin(office.orbit.theta));
    office.target.addScaledVector(right, cx * halfW * 0.85);
    office.target.y += cy * halfH * 0.85;
  }
}

function updateCamera(office) {
  const { radius, theta, phi } = office.orbit;
  const sinPhi = Math.sin(phi);
  office.camera.position.set(
    office.target.x + radius * sinPhi * Math.sin(theta),
    office.target.y + radius * Math.cos(phi),
    office.target.z + radius * sinPhi * Math.cos(theta)
  );
  office.camera.lookAt(office.target);
}

function setupControls(office) {
  const canvas = office.canvas;
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  let moved = 0;
  const pointers = new Map();
  let pinchStart = 0;
  const markInteract = () => { office.lastInteract = performance.now(); office.autoRotate = false; };

  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 1) { dragging = true; lastX = event.clientX; lastY = event.clientY; moved = 0; }
    else if (pointers.size === 2) {
      const pts = Array.from(pointers.values());
      pinchStart = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
    }
  });

  canvas.addEventListener("pointermove", (event) => {
    if (!pointers.has(event.pointerId)) return;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 2 && pinchStart) {
      const pts = Array.from(pointers.values());
      const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
      office.orbit.radius = clamp(office.orbit.radius * (pinchStart / Math.max(1, dist)), 4, office.maxRadius || 120);
      pinchStart = dist;
      markInteract();
      return;
    }
    if (!dragging) return;
    const dx = event.clientX - lastX;
    const dy = event.clientY - lastY;
    moved += Math.abs(dx) + Math.abs(dy);
    lastX = event.clientX;
    lastY = event.clientY;
    office.orbit.theta -= dx * 0.005;
    office.orbit.phi = clamp(office.orbit.phi - dy * 0.004, 0.3, 1.24);
    markInteract();
  });

  const end = (event) => {
    if (pointers.has(event.pointerId)) pointers.delete(event.pointerId);
    if (pointers.size < 2) pinchStart = 0;
    if (dragging && moved < 6) pickSeat(office, event);
    dragging = false;
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  canvas.addEventListener("wheel", (event) => {
    event.preventDefault();
    office.orbit.radius = clamp(office.orbit.radius + event.deltaY * 0.05, 4, office.maxRadius || 120);
    markInteract();
  }, { passive: false });
  canvas.addEventListener("dblclick", () => { office.autoRotate = true; office.lastInteract = 0; });
}

function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

/* ------------------------------------------------------------------ الدخول للمكتب */

function focusDesk(office, seatId) {
  if (!office || !seatId) return;
  const desk = office.seats.get(seatId);
  if (!desk) return;
  const p = desk.group.position;
  office.focusSeat = seatId;
  office.autoRotate = false;
  office.lastInteract = performance.now();
  office.camTween = {
    target: new THREE.Vector3(p.x, 1.15, p.z - 0.2),
    radius: 6.2,
    phi: 1.02,
    theta: 0.32,
  };
  const btn = $("back-btn");
  if (btn) btn.classList.remove("hidden");
}

function resetView(office) {
  if (!office || !office.base) return;
  office.focusSeat = null;
  office.camTween = {
    target: office.base.target.clone(),
    radius: office.base.radius,
    phi: office.base.phi,
    theta: office.base.theta,
  };
  const btn = $("back-btn");
  if (btn) btn.classList.add("hidden");
}

function stepCamera(office) {
  const tw = office.camTween;
  if (!tw) return;
  const k = 0.14;
  office.orbit.radius += (tw.radius - office.orbit.radius) * k;
  office.orbit.phi += (tw.phi - office.orbit.phi) * k;
  let dTheta = tw.theta - office.orbit.theta;
  while (dTheta > Math.PI) dTheta -= Math.PI * 2;
  while (dTheta < -Math.PI) dTheta += Math.PI * 2;
  office.orbit.theta += dTheta * k;
  office.target.lerp(tw.target, k);
  if (Math.abs(tw.radius - office.orbit.radius) < 0.12 && office.target.distanceTo(tw.target) < 0.06) {
    office.orbit.radius = tw.radius;
    office.orbit.phi = tw.phi;
    office.orbit.theta = tw.theta;
    office.target.copy(tw.target);
    office.camTween = null;
  }
}


function pickSeat(office, event) {
  const rect = office.canvas.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1
  );
  const raycaster = new THREE.Raycaster();
  raycaster.setFromCamera(pointer, office.camera);
  const hits = raycaster.intersectObjects(office.pickables, false);
  if (!hits.length) return;
  const seatId = hits[0].object.userData.seatId;
  if (seatId) openSeatPanel(seatId);
}

/* ------------------------------------------------------------------ الكلاب */

const DOG_SPEED = 3.1;

function makeDog(bodyColor, earColor) {
  const group = new THREE.Group();
  const fur = mat(bodyColor, { roughness: 0.9, metalness: 0.02, emissive: bodyColor, emissiveIntensity: 0.18 });
  const dark = mat(earColor, { roughness: 0.9, emissive: earColor, emissiveIntensity: 0.08 });

  const body = box(0.82, 0.34, 0.34, fur);
  body.position.set(0, 0.5, 0);
  group.add(body);
  const rump = box(0.26, 0.32, 0.32, fur);
  rump.position.set(-0.36, 0.5, 0);
  group.add(rump);
  const chest = box(0.26, 0.32, 0.34, fur);
  chest.position.set(0.4, 0.5, 0);
  group.add(chest);
  const head = box(0.3, 0.3, 0.3, fur);
  head.position.set(0.6, 0.66, 0);
  group.add(head);
  const snout = box(0.2, 0.15, 0.18, dark);
  snout.position.set(0.8, 0.58, 0);
  group.add(snout);
  const nose = box(0.06, 0.06, 0.1, mat(0x1a1a1f, { roughness: 0.6 }));
  nose.position.set(0.9, 0.59, 0);
  group.add(nose);
  [-1, 1].forEach((s) => {
    const ear = box(0.08, 0.18, 0.07, dark);
    ear.position.set(0.53, 0.86, s * 0.11);
    group.add(ear);
    const eye = box(0.04, 0.04, 0.03, mat(0x101014, { roughness: 0.4 }));
    eye.position.set(0.75, 0.7, s * 0.13);
    group.add(eye);
  });
  const tail = box(0.07, 0.07, 0.3, dark);
  tail.position.set(-0.46, 0.68, 0);
  tail.rotation.x = 1.15;
  group.add(tail);
  [[0.3, 0.11], [0.3, -0.11], [-0.26, 0.11], [-0.26, -0.11]].forEach(([lx, lz]) => {
    const leg = box(0.09, 0.36, 0.09, dark);
    leg.position.set(lx, 0.18, lz);
    group.add(leg);
  });

  // الملف اللي بيشيله
  const envelope = box(0.34, 0.05, 0.24, new THREE.MeshStandardMaterial({
    color: 0xf8ecc9, emissive: 0xffe3a3, emissiveIntensity: 0.55, roughness: 0.65,
  }));
  envelope.position.set(0.02, 0.72, 0);
  envelope.rotation.y = 0.2;
  envelope.visible = false;
  group.add(envelope);

  group.scale.setScalar(1.18);
  return { group, envelope, tail };
}

function buildDogs(office) {
  const specs = [
    { color: 0x8a6440, ear: 0x4d3623, home: { x: -9, z: -8.7 } },
    { color: 0xd9dee9, ear: 0x8e97a8, home: { x: 2.5, z: -0.3 } },
  ];
  specs.forEach((spec, i) => {
    const dog = makeDog(spec.color, spec.ear);
    dog.group.position.set(spec.home.x, 0, spec.home.z);
    office.scene.add(dog.group);
    office.dogs.push({
      group: dog.group, envelope: dog.envelope, tail: dog.tail,
      state: "sit", path: [], target: null, trip: null,
      waitUntil: performance.now() + 1500 + i * 900,
      home: spec.home, phase: Math.random() * 6, bob: 0,
    });
  });
}

function deskPoint(seatId) {
  const office = view.office;
  const desk = office && office.seats.get(seatId);
  if (!desk) return null;
  return { x: desk.group.position.x, z: desk.group.position.z + 1.75 };
}

function nearestAisle(z) {
  let best = AISLES[0];
  let bestD = Infinity;
  AISLES.forEach((a) => {
    const d = Math.abs(a - z);
    if (d < bestD) { bestD = d; best = a; }
  });
  return best;
}

function dogPath(from, to) {
  const points = [];
  if (Math.abs(from.z - to.z) > 2.2) {
    const aisle = nearestAisle((from.z + to.z) / 2);
    points.push({ x: from.x, z: aisle });
    points.push({ x: to.x, z: aisle });
  }
  points.push({ x: to.x, z: to.z });
  return points;
}

// كل تسليم بين كرسيين = رحلة لكلب
function queueHandoffTrips(office, handoffs) {
  if (!office.dogs.length) return;
  if (office.lastHandoffId === null) {
    // أول تحميل: منعملش رحلات للماضي
    office.lastHandoffId = handoffs.length ? handoffs[0].id : "";
    return;
  }
  const fresh = [];
  for (const item of handoffs) {
    if (item.id === office.lastHandoffId) break;
    fresh.unshift(item);
  }
  if (fresh.length) {
    office.lastHandoffId = handoffs[0].id;
    fresh.forEach((item) => {
      if (office.trips.length < 6) office.trips.push(item);
    });
  }
  office.dogs.forEach((dog) => {
    if (dog.state === "sit" || dog.state === "idle") assignTrip(office, dog);
  });
}

function assignTrip(office, dog) {
  if (!office.trips.length) return false;
  const trip = office.trips.shift();
  const from = deskPoint(trip.from);
  const to = deskPoint(trip.to);
  if (!from || !to) return false;
  dog.trip = trip;
  dog.state = "tripPickup";
  dog.path = dogPath({ x: dog.group.position.x, z: dog.group.position.z }, from);
  dog.envelope.visible = false;
  return true;
}

function wanderTarget(dog) {
  const aisle = AISLES[Math.random() < 0.5 ? 0 : 1];
  return {
    x: clamp(-22 + Math.random() * 44, -22, 22),
    z: clamp(aisle + (Math.random() - 0.5) * 1.6, -6.8, 6.2),
  };
}

function animateDogs(office) {
  const now = performance.now();
  office.dogs.forEach((dog) => {
    const pos = dog.group.position;
    dog.phase += 0.06;

    if (dog.state === "sit" || dog.state === "idle") {
      dog.tail.rotation.z = Math.sin(now / 320 + dog.phase) * 0.35;
      dog.group.rotation.x = 0;
      if (now > dog.waitUntil) {
        if (!assignTrip(office, dog)) {
          dog.state = "wander";
          dog.path = [wanderTarget(dog)];
        }
      }
      return;
    }

    const step = (DOG_SPEED * (dog.state === "wander" ? 0.55 : 1)) / 60;
    const point = dog.path[0];
    if (!point) {
      // وصل
      if (dog.state === "tripPickup") {
        dog.envelope.visible = true;
        dog.state = "tripDrop";
        dog.path = dogPath({ x: pos.x, z: pos.z }, deskPoint(dog.trip.to) || { x: pos.x, z: pos.z });
      } else if (dog.state === "tripDrop") {
        dog.envelope.visible = false;
        dog.trip = null;
        dog.state = "sit";
        dog.waitUntil = now + 1200 + Math.random() * 2200;
      } else {
        dog.state = "sit";
        dog.waitUntil = now + 2600 + Math.random() * 4200;
      }
      return;
    }

    const dx = point.x - pos.x;
    const dz = point.z - pos.z;
    const dist = Math.hypot(dx, dz);
    if (dist < 0.12) {
      dog.path.shift();
      return;
    }
    const nx = dx / dist;
    const nz = dz / dist;
    pos.x += nx * step;
    pos.z += nz * step;
    const targetAngle = Math.atan2(-nz, nx);
    let diff = targetAngle - dog.group.rotation.y;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    dog.group.rotation.y += diff * 0.18;
    dog.bob += 0.35;
    pos.y = Math.abs(Math.sin(dog.bob)) * 0.045;
    dog.tail.rotation.z = Math.sin(dog.bob * 2) * 0.45;
  });
}
/* ------------------------------------------------------------------ الواجهة */

function setStatus(text, tone) {
  const node = $("status-line");
  node.textContent = text;
  node.style.color = tone === "bad" ? "#fca5a5" : tone === "good" ? "#a7f3c9" : "";
}

function renderAll() {
  const data = view.data;
  if (!data) return;
  const seats = data.seats || [];
  const agents = seats.filter((s) => s.kind === "agent" && s.hired);
  const active = seats.filter((s) => s.hired && (s.status === "working" || s.status === "waiting"));
  const totals = data.totals || {};

  $("stat-active").textContent = fmtNum(active.length);
  $("stat-tokens").textContent = fmtNum(totals.tokens_today);
  $("stat-done").textContent = fmtNum(totals.tasks_done);
  const hiredAll = seats.filter((s) => s.hired !== false);
  const standing = hiredAll.filter((s) => s.kind === "agent" &&
    (s.status || "idle") === "idle").length;
  const unhired = seats.length - hiredAll.length;
  $("subtitle").textContent = fmtNum(agents.length) + " موظف متوظف · " + fmtNum(standing) + " واقف" +
    (unhired ? " · " + fmtNum(unhired) + " مش متوظف" : "") + " · " + fmtNum(seats.length) + " كرسي";
  const agentsNode = $("agents");
  if (agentsNode && !agentsNode.dataset.touched && data.candidates) {
    agentsNode.value = String(Math.min(3, Math.max(1, Number(data.candidates) || 3)));
  }
  const standingNode = $("stat-standing");
  if (standingNode) standingNode.textContent = fmtNum(standing);

  const dry = data.company.mode === "dry";
  const modeBadge = $("mode-badge");
  modeBadge.textContent = dry ? "وضع تجربة — بدون مفتاح" : "متصل بالموديل";
  modeBadge.className = "badge" + (dry ? "" : " live");
  $("model-badge").textContent = dry ? "الكتابة قوالب محلية" : data.company.model;
  if (data.company.blocked_reason) {
    $("mode-badge").textContent = "السقف اليومي خلص";
    $("mode-badge").className = "badge";
    $("mode-badge").style.borderColor = "rgba(239,68,68,.5)";
    $("mode-badge").style.color = "#fecaca";
  }

  const lastRun = data.last_run;
  const deliverableBtn = $("deliverable-btn");
  deliverableBtn.classList.toggle("hidden", !(lastRun && lastRun.deliverable));
  if (lastRun && lastRun.deliverable) {
    deliverableBtn.textContent = "آخر تسليم · " + fmtTime(lastRun.at);
  }

  const runBtn = $("run-btn");
  runBtn.disabled = view.busy;
  runBtn.textContent = view.busy ? "الشركة شغالة…" : "شغّل الشركة";

  if (view.busy) {
    const working = view.steps.find((s) => s.status === "working");
    if (working) {
      setStatus(working.seat_name + " — " + working.task + "…");
    } else {
      setStatus("الشركة بتشتغل…");
    }
  } else if (lastRun && lastRun.status === "blocked") {
    setStatus(lastRun.error || "سقف الموديل المجاني خلص النهاردة — الشركة ترجع بكرة.", "bad");
  } else if (lastRun && lastRun.status === "failed") {
    setStatus("آخر تشغيل وقف: " + (lastRun.error || "خطأ مش معروف"), "bad");
  } else if (lastRun && lastRun.status === "done") {
    setStatus("آخر تسليم جاهز: " + lastRun.request.slice(0, 70), "good");
  }

  renderTeam(seats, data.departments || []);
  renderLog();
  renderProps();
}

function statusLabel(seat) {
  if (seat.hired === false) return UNHIRED_LABEL;
  const meta = STATUS_META[seat.status] || STATUS_META.idle;
  return meta.label;
}
function statusColor(seat) {
  if (seat.hired === false) return GREY;
  const meta = STATUS_META[seat.status] || STATUS_META.idle;
  return meta.color;
}

function renderTeam(seats, departments) {
  const box = $("tab-team");
  const groups = new Map(departments.map((d) => [d.id, []]));
  seats.forEach((seat) => {
    if (!groups.has(seat.dept)) groups.set(seat.dept, []);
    groups.get(seat.dept).push(seat);
  });
  let html = '<button class="scan-btn" id="hire-btn" type="button">＋ ضيف موظف للشركة</button>';
  departments.forEach((dept) => {
    const list = groups.get(dept.id) || [];
    if (!list.length) return;
    const hiredCount = list.filter((s) => s.hired).length;
    const ordered = list.slice().sort((a, b) => (b.manager ? 1 : 0) - (a.manager ? 1 : 0));
    html += '<div class="dept-head"><span class="dot" style="background:' + dept.color + '"></span>' +
      esc(dept.name) + '<span class="count">' + hiredCount + "/" + list.length + "</span></div>";
    ordered.forEach((seat) => {
      const tokens = seat.tokens_today || 0;
      html += '<button class="seat-row' + (seat.hired === false ? " grey" : "") +
        (seat.manager ? " mgr" : " under") +
        '" data-seat="' + esc(seat.id) + '" type="button">' +
        '<span class="sdot" style="background:' + statusColor(seat) + '"></span>' +
        '<span style="min-width:0"><span class="sname">' + esc(seat.name) +
        (seat.manager ? '<span class="mgr-tag">مدير القسم</span>' : "") + "</span><br>" +
        '<span class="srole">' + esc(seat.role) + "</span></span>" +
        '<span class="smeta"><span class="stok">' + (tokens ? fmtNum(tokens) + " توكن" : "—") + "</span><br>" +
        '<span class="sstat">' + esc(statusLabel(seat)) + "</span></span></button>";
    });
  });
  box.innerHTML = html;
  const hireBtn = $("hire-btn");
  if (hireBtn) hireBtn.addEventListener("click", openHireHelp);
  box.querySelectorAll("[data-seat]").forEach((node) => {
    node.addEventListener("click", () => openSeatPanel(node.getAttribute("data-seat")));
  });
}

function candGroups() {
  const groups = new Map();
  (view.candidates || []).forEach((cand) => {
    const key = (cand.run_id || "") + "||" + (cand.task_key || "");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(cand);
  });
  return groups;
}

function renderCandidates() {
  const groups = candGroups();
  if (!groups.size) return "";
  let html = '<div class="cand-head">المرشحين — كل مهمة بتتوزّع على أكتر من موظف، والحكم بيختار أو يدمج</div>';
  groups.forEach((items) => {
    const task = (items[0] && items[0].task_key) || "مهمة";
    const chosen = items.find((c) => c.chosen);
    const reason = (chosen && chosen.note) || (items[0] && items[0].note) || "";
    html += '<div class="cand-group"><div class="cand-task">' + esc(task) +
      '<span class="cand-count">' + items.length + " مرشحين</span></div>";
    items.forEach((cand) => {
      const score = cand.score ? cand.score + "/10" : "—";
      const chip = cand.status === "skipped" ? "اتخطى" : cand.chosen ? "اتختار" : "اترفض";
      html += '<button class="cand-row' + (cand.chosen ? " win" : "") +
        '" data-cand="' + esc(cand.id) + '" type="button">' +
        '<span class="cand-who">' + esc(cand.seat_name) + '<small>' + esc(cand.role || "") + "</small></span>" +
        '<span class="cand-score">' + esc(score) + "</span>" +
        '<span class="cand-chip ' + (cand.chosen ? "ok" : cand.status === "skipped" ? "dry" : "bad") + '">' +
        esc(chip) + "</span></button>";
    });
    if (reason) html += '<div class="cand-reason">سبب الحكم: ' + esc(reason) + "</div>";
    html += "</div>";
  });
  return html;
}

function renderLog() {
  const box = $("tab-log");
  if (!view.steps.length && !(view.candidates || []).length) {
    box.innerHTML = '<div class="empty">لسه مفيش شغل. اكتب طلب تحت وشغّل الشركة.</div>';
    return;
  }
  box.innerHTML = renderCandidates() + view.steps.map((step) => {
    const chipClass = step.status === "failed" ? "chip bad" : step.mode === "dry" ? "chip dry" : "chip ok";
    const chipText = step.status === "failed" ? "فشل" : step.mode === "dry" ? "تجربة" : "مباشر";
    return '<div class="log-item"><div class="log-top">' +
      '<b>' + esc(step.seat_name) + "</b>" +
      '<span class="' + chipClass + '">' + chipText + "</span>" +
      '<span class="time">' + fmtTime(step.started_at) + "</span></div>" +
      '<div class="log-task">' + esc(step.task) + "</div>" +
      '<div class="log-tok">' + (step.tokens ? fmtNum(step.tokens) + " توكن" : "لسه") +
      (step.status === "working" ? " · شغّال دلوقتي" : "") + "</div></div>";
  }).join("");
  box.querySelectorAll("[data-cand]").forEach((node) => {
    node.addEventListener("click", () => openCandidate(node.getAttribute("data-cand")));
  });
}

function openCandidate(id) {
  const cand = (view.candidates || []).find((c) => c.id === id);
  if (!cand) return;
  const text = cand.output || "";
  const status = cand.status === "skipped" ? "اتخطى — مفيش ميزانية توكن كفاية"
    : cand.chosen ? "اتختار" : "اترفض";
  openModal(
    "<h3>" + esc(cand.seat_name) + " — " + esc(cand.role || "") + "</h3>" +
    '<div class="m-sub">' + esc(cand.task_key || "") + " · الدرجة " +
    (cand.score ? esc(cand.score + "/10") : "—") + " · " + esc(status) +
    " · " + fmtNum(cand.tokens || 0) + " توكن</div>" +
    (cand.note ? '<div class="m-label">كلام بوابة الجودة</div><div class="m-task">' +
      esc(cand.note) + "</div>" : "") +
    '<div class="m-label">نص المرشح</div>' +
    (text.trim() ? '<pre class="deliverable">' + esc(text) + "</pre>"
      : '<div class="m-task">المرشح ده متسجلش نصه لأنه اتخطى.</div>')
  );
}

function reviewNumbers(review) {
  let digest = {};
  try { digest = JSON.parse(review.digest || "{}"); } catch (e) { digest = {}; }
  const parts = [];
  if (digest.runs_total !== undefined) parts.push(digest.runs_total + " تشغيل");
  if (digest.steps_total !== undefined) parts.push(digest.steps_total + " خطوة");
  if (digest.tokens_total !== undefined) parts.push(fmtNum(digest.tokens_total) + " توكن");
  if (digest.runs_failed) parts.push(digest.runs_failed + " فشل");
  if (digest.proposals_rejected) parts.push(digest.proposals_rejected + " اقتراح مرفوض");
  return parts.join(" · ");
}

function reviewCard(review) {
  const status = review.status || "pending";
  const chip = status === "pending" ? '<span class="chip">قيد قرارك</span>'
    : status === "approved" ? '<span class="chip ok">اتعتمد</span>'
      : '<span class="chip bad">مرفوض</span>';
  const repeat = review.repeat_of
    ? '<div class="rev-warn">تنبيه: الاقتراح ده قريب من اقتراح مرفوض قبل كده: ' + esc(review.repeat_of) + "</div>"
    : "";
  const decision = (review.decision_note || review.apply_note)
    ? '<div class="rev-note">' + esc(review.apply_note || review.decision_note) + "</div>"
    : "";
  const hire = isHireItem(review) && status === "pending"
    ? (review.hired_seat ? '<div class="rev-actions"><span class="chip ok">اتوظف ✓</span></div>'
      : '<div class="rev-actions">' + hireLinkHTML(review) + "</div>")
    : "";
  const actions = status === "pending" && !STATIC
    ? '<div class="rev-actions">' +
      '<button class="btn tiny primary" type="button" data-decide="' + esc(review.id) + '" data-approve="1">موافق — طبّقه</button>' +
      '<button class="btn tiny ghost" type="button" data-decide="' + esc(review.id) + '" data-approve="0">رفض</button>' +
      "</div>"
    : "";
  return '<div class="rev-card ' + status + '">' +
    '<div class="rev-top"><b>مراجعة ' + esc(fmtDay(review.review_date)) + "</b>" + chip + "</div>" +
    '<div class="rev-nums">' + esc(reviewNumbers(review)) + "</div>" +
    "<h4>" + esc(review.title || "") + "</h4>" +
    (review.why ? '<p class="rev-why">' + esc(review.why) + "</p>" : "") +
    (review.body ? '<p class="rev-body">' + esc(review.body) + "</p>" : "") +
    repeat + decision + hire + actions +
    '<div class="rev-foot">نوع التغيير: ' + esc(review.kind || "—") +
    (review.target ? " · " + esc(review.target) : "") +
    " · كلّفت " + fmtNum(review.tokens) + " توكن</div>" +
    "</div>";
}

function renderReviews() {
  const list = view.reviews || [];
  if (!list.length) {
    return '<div class="empty">لسه مفيش مراجعة يومية. الشركة بتراجع نفسها بعد الساعة ٨ بالليل، ' +
      "أو دوس «راجع النهاردة».</div>";
  }
  return list.map(reviewCard).join("");
}

async function decideReview(id, approved) {
  try {
    await getJSON("/api/review/decide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: id, approved: approved }),
    });
    setStatus(approved ? "الاقتراح اتعتمد." : "الاقتراح اترفض واتسجل.", "good");
    await poll();
  } catch (err) {
    setStatus(err.message, "bad");
  }
}

async function runDailyReview() {
  try {
    await getJSON("/api/review", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    setStatus("مدير المنتج بيراجع سجل النهاردة…");
    closeDrawer();
    setTimeout(poll, 2500);
  } catch (err) {
    setStatus(err.message, "bad");
  }
}

function renderProps() {
  const box = $("tab-props");
  let html = STATIC ? "" : '<div class="prop-actions">' +
    '<button class="scan-btn" id="scan-btn" type="button">خلّي المحدّث يدوّر على جديد</button>' +
    '<button class="scan-btn review-btn" id="review-btn" type="button">راجع النهاردة</button></div>';
  html += '<div class="m-label">المراجعة اليومية — اقتراح واحد في اليوم</div>';
  html += renderReviews();
  html += '<div class="m-label">اقتراحات المحدّث</div>';
  if (!view.proposals.length) {
    html += '<div class="empty">مفيش اقتراحات لسه. المحدّث بيدوّر مع كل طلب، أو دوس الزرار فوق.</div>';
  } else {
    html += view.proposals.map((prop) => {
      const ok = prop.status === "معتمد للمراجعة";
      const hire = isHireItem(prop);
      const action = prop.hired_seat
        ? '<span class="chip ok">اتوظف ✓</span>'
        : (hire ? hireLinkHTML(prop) : "");
      return '<div class="prop"><h4>' + esc(prop.title) + "</h4><p>" + esc(prop.why) + "</p>" +
        (hire && prop.duty ? '<p style="margin-top:6px">' + esc(prop.duty) + "</p>" : "") +
        '<div class="pfoot"><span class="chip ' + (ok ? "ok" : "bad") + '">' + esc(prop.status) + "</span>" +
        '<span>' + fmtTime(prop.created_at) + "</span></div>" +
        (action ? '<div class="pfoot" style="margin-top:8px">' + action + "</div>" : "") +
        "</div>";
    }).join("");
  }
  html += '<div class="empty" style="padding:14px 6px;text-align:start">المحدّث بيقترح من معرفة الموديل، ' +
    "مش من بحث حي على النت. أي اقتراح بيتوقف لحد ما محمد يوافق، والكود اللي يقترحه بيتراجع قبل ما يدخل الشركة.</div>";
  box.innerHTML = html;
  const scanBtn = $("scan-btn");
  if (scanBtn) scanBtn.addEventListener("click", runScan);
  const reviewBtn = $("review-btn");
  if (reviewBtn) reviewBtn.addEventListener("click", runDailyReview);
  box.querySelectorAll("[data-decide]").forEach((btn) => {
    btn.addEventListener("click", () => {
      decideReview(btn.getAttribute("data-decide"), btn.getAttribute("data-approve") === "1");
    });
  });
}

/* ------------------------------------------------------------------ النوافذ */

function openModal(html) {
  $("modal-body").innerHTML = html;
  $("modal").hidden = false;
  document.body.classList.add("modal-open");
}

function closeModal() {
  $("modal").hidden = true;
  $("modal-body").innerHTML = "";
  document.body.classList.remove("modal-open");
  view.modalSeat = null;
  view.panelSig = "";
}

function seatStatusChip(seat) {
  if (seat.hired === false) return '<span class="st-chip">' + UNHIRED_LABEL + "</span>";
  const meta = STATUS_META[seat.status] || STATUS_META.idle;
  return '<span class="st-chip" style="color:' + meta.color + ";border-color:" + meta.color +
    "55;background:" + meta.color + '1a">' + meta.label + "</span>";
}

const CODE_LINE = /^\s{0,8}(def |class |import |from \S+ import|function |const |let |var |if \(|for \(|while \(|return |<\/?[a-z][\w-]*>|#include|public |private |SELECT |CREATE TABLE|INSERT INTO)/;

function looksLikeCode(text) {
  if (!text) return false;
  if (/```/.test(text)) return true;
  const lines = text.split("\n").slice(0, 60).filter((line) => line.trim());
  if (!lines.length) return false;
  let hits = 0;
  lines.forEach((line) => { if (CODE_LINE.test(line)) hits += 1; });
  return hits >= 3 || (hits >= 2 && hits / lines.length > 0.3);
}

function cleanCode(text) {
  const match = (text || "").match(/```[a-zA-Z]*\n([\s\S]*?)```/);
  return match ? match[1].replace(/\s+$/, "") : (text || "");
}

function stepsWord(n) {
  if (n === 1) return "خطوة واحدة";
  if (n === 2) return "خطوتين";
  if (n >= 3 && n <= 10) return n + " خطوات";
  return n + " خطوة";
}

function fmtDay(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00:00");
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("ar-EG-u-nu-latn", { day: "numeric", month: "long", year: "numeric" });
}

function stepBlock(step, index, autoOpen) {
  const raw = step.output || "";
  const isCode = looksLikeCode(raw);
  const body = isCode ? cleanCode(raw) : raw;
  const meta = [];
  if (step.ended_at || step.started_at) meta.push(fmtTime(step.ended_at || step.started_at));
  if (step.tokens) meta.push(fmtNum(step.tokens) + " توكن");
  meta.push(step.mode === "dry" ? "تجربة" : "مباشر");
  if (step.status === "failed") meta.push("فشل");
  if (step.status === "working") meta.push("شغّال دلوقتي");

  let inner;
  if (!body.trim()) {
    inner = '<div class="step-empty">الخطوة دي مفيش معاها ناتج محفوظ' +
      (step.status === "working" ? " — لسه شغّال فيها." : ".") + "</div>";
  } else {
    view.copyStore.set(String(index), body);
    inner = '<pre class="' + (isCode ? "code" : "text") + '">' + esc(body) + "</pre>" +
      '<div class="step-foot"><button class="btn tiny ghost" type="button" data-copy="' + index +
      '">انسخ الناتج</button><span class="step-kind">' + (isCode ? "كود" : "نص") +
      (step.model ? " · " + esc(step.model) : "") + "</span></div>";
  }
  return '<details class="step" data-i="' + index + '"' + (autoOpen ? " open" : "") +
    "><summary><b>" + esc(step.task) +
    '</b><span class="step-meta">' + esc(meta.join(" · ")) + "</span></summary>" + inner + "</details>";
}

function renderSeatPanel(data) {
  const seat = data.seat || {};
  const steps = data.steps || [];
  const remaining = data.remaining || [];
  const run = data.run || {};
  const sig = JSON.stringify([seat.status, seat.task, seat.tokens_today,
    steps.map((x) => x.id + ":" + x.status + ":" + (x.tokens || 0)), remaining, run.id]);
  if (sig === view.panelSig) return;
  view.panelSig = sig;
  const autoOpenFirst = !view.panelOpened;
  view.panelOpened = true;
  view.copyStore = new Map();

  const openIdx = new Set();
  document.querySelectorAll("#modal-body details[data-i]").forEach((node) => {
    if (node.open) openIdx.add(node.getAttribute("data-i"));
  });

  const dept = (view.data && (view.data.departments || []).find((d) => d.id === seat.dept)) || { name: "" };
  const deptSeats = (view.data && view.data.seats) || [];
  const mgrSeat = deptSeats.find((s) => s.dept === seat.dept && s.manager);
  const mgrName = mgrSeat && mgrSeat.id !== seat.id ? mgrSeat.name : "";
  const isWorking = seat.status === "working";
  const current = seat.hired === false
    ? "الكرسي ده مش متوظف، فمفيش شغل عليه ومش بيصرف أي توكن."
    : (seat.task ? seat.task
      : (isWorking ? "شغّال" : "موظف واقف — مستعد يستلم شغل في قسمه، ومش بيصرف توكن لحد ما يجيله."));

  let html = '<div class="panel-head"><div>' +
    "<h3>" + esc(seat.name) + seatStatusChip(seat) + "</h3>" +
    '<div class="m-sub">' + esc(seat.role) + " · " + esc(dept.name) +
    (seat.manager ? " · مدير القسم" : (mgrName ? " · تحت مدير: " + esc(mgrName) : "")) +
    " · توكن النهاردة " + fmtNum(seat.tokens_today) + "</div>" +
    '<div class="m-model">الموديل: <span dir="ltr">' + esc(seat.model || "—") + "</span></div></div>" +
    '<button class="btn tiny ghost" id="focus-btn" type="button">قرّب على المكتب</button></div>';

  html += '<div class="m-label">شغال دلوقتي</div><div class="m-task">' + esc(current) + "</div>";
  if (run.request) {
    html += '<div class="m-label">الطلب اللي شغالين عليه</div><div class="m-task">' + esc(run.request) + "</div>";
  }
  if (seat.last_summary) {
    html += '<div class="m-label">آخر نتيجة</div><div class="m-task">' + esc(seat.last_summary) + "</div>";
  }

  html += '<div class="m-label">المتبقي عليه</div>';
  if (remaining.length) {
    html += '<ul class="remain">' + remaining.map((t) => "<li>" + esc(t) + "</li>").join("") + "</ul>";
  } else {
    html += '<div class="m-task">مفيش حاجة مستنية منه دلوقتي.</div>';
  }

  html += '<div class="m-label">اللي عمله (' + (steps.length ? stepsWord(steps.length) : "لسه مفيش") + ")</div>";
  if (steps.length) {
    html += '<div class="steps">' +
      steps.map((step, i) => stepBlock(step, i, autoOpenFirst && i === 0)).join("") + "</div>";
  } else {
    html += '<div class="m-task">لسه مكتبه نضيف — مفيش أي شغل اتعمل من الكرسي ده.</div>';
  }

  $("modal-body").innerHTML = html;
  openIdx.forEach((idx) => {
    const node = document.querySelector('#modal-body details[data-i="' + idx + '"]');
    if (node) node.open = true;
  });
  const focusBtn = $("focus-btn");
  if (focusBtn) focusBtn.addEventListener("click", () => focusDesk(view.office, seat.id));
  document.querySelectorAll("#modal-body [data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = view.copyStore.get(btn.getAttribute("data-copy")) || "";
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = "اتنسخ";
      } catch (e) {
        btn.textContent = "مش قادر أنسخ — حدّد النص بيدك";
      }
      setTimeout(() => { btn.textContent = "انسخ الناتج"; }, 1800);
    });
  });
}

async function openSeatPanel(seatId) {
  const seat = view.data && (view.data.seats || []).find((s) => s.id === seatId);
  view.modalSeat = seatId;
  view.panelSig = "";
  view.panelOpened = false;
  openModal('<div class="m-loading">بنجيب شغل ' + esc(seat ? seat.name : "الموظف") + "…</div>");
  focusDesk(view.office, seatId);
  await refreshSeatPanel(false);
}

/* في النسخة المنشورة مفيش سيرفر، فبنبني بيانات الكرسي من الحالة والسجل نفسهم. */
function staticSeatPayload(seatId) {
  const state = view.data || {};
  const seat = (state.seats || []).find((s) => s.id === seatId) || {};
  const steps = (view.steps || []).filter((s) => s.seat_id === seatId);
  const run = state.last_run || {};
  const doneKeys = new Set(steps.filter((s) => s.status === "done" && s.task_key)
    .map((s) => s.task_key));
  const remaining = (run.plan || [])
    .filter((t) => t && t.title && !doneKeys.has(t.title))
    .map((t) => t.title);
  return {
    seat: seat,
    steps: steps,
    remaining: remaining,
    run: { id: run.id, request: run.request, status: run.status, at: run.at },
  };
}

async function refreshSeatPanel(silent) {
  if (!view.modalSeat) return;
  try {
    const data = STATIC
      ? staticSeatPayload(view.modalSeat)
      : await getJSON("/api/seat?id=" + encodeURIComponent(view.modalSeat));
    renderSeatPanel(data);
  } catch (err) {
    if (!silent) openModal('<div class="m-loading">' + esc(err.message) + "</div>");
  }
}

async function openDeliverable() {
  try {
    let data;
    if (STATIC) {
      const name = (view.data && view.data.last_run && view.data.last_run.deliverable) || "";
      const res = await fetch("../outputs/" + encodeURIComponent(name));
      if (!name || !res.ok) throw new Error("مفيش تسليم محفوظ في الريبو.");
      data = { name: name, text: await res.text() };
    } else {
      data = await getJSON("/api/deliverable");
    }
    openModal(
      "<h3>آخر تسليم</h3>" +
      '<div class="m-sub">' + esc(data.name || "") + "</div>" +
      '<pre class="deliverable">' + esc(data.text || "") + "</pre>" +
      '<div class="m-actions"><button class="btn ghost" id="copy-deliverable" type="button">انسخ النص</button></div>'
    );
    const copyBtn = $("copy-deliverable");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(data.text || "");
          copyBtn.textContent = "اتنسخ";
        } catch (e) {
          copyBtn.textContent = "مش قادر أنسخ — حدّد النص بيدك";
        }
      });
    }
  } catch (err) {
    setStatus(err.message, "bad");
  }
}

/* ------------------------------------------------------------------ التشغيل */

async function runRequest() {
  const input = $("request");
  const text = input.value.trim();
  if (!text) {
    setStatus("اكتب طلب الأول.", "bad");
    input.focus();
    return;
  }
  $("run-btn").disabled = true;
  setStatus("بنسلّم الطلب لمدير المشاريع…");
  try {
    const agentsNode = $("agents");
    const candidates = Number(agentsNode ? agentsNode.value : 3) || 3;
    await getJSON("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request: text, candidates: candidates }),
    });
    setStatus("الشركة بدأت. تابع الوكلاء في المكتب.", "good");
    await poll();
  } catch (err) {
    setStatus(err.message, "bad");
    $("run-btn").disabled = view.busy;
  }
}

async function runScan() {
  try {
    await getJSON("/api/scan", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    setStatus("المحدّث بيدوّر على جديد…");
    closeDrawer();
    await poll();
  } catch (err) {
    setStatus(err.message, "bad");
  }
}

function runDemo() {
  const text = SAMPLE_REQUESTS[Math.floor(Math.random() * SAMPLE_REQUESTS.length)];
  $("request").value = text;
  runRequest();
}

/* ------------------------------------------------------------------ ربط الأحداث */

function switchTab(tab) {
  view.tab = tab;
  document.querySelectorAll(".tab").forEach((node) => {
    node.classList.toggle("active", node.getAttribute("data-tab") === tab);
  });
  $("tab-team").hidden = tab !== "team";
  $("tab-log").hidden = tab !== "log";
  $("tab-props").hidden = tab !== "props";
}

function openDrawer() { $("side").classList.add("open"); }
function closeDrawer() { $("side").classList.remove("open"); }

function wireUI() {
  document.querySelectorAll(".tab").forEach((node) => {
    node.addEventListener("click", () => switchTab(node.getAttribute("data-tab")));
  });
  $("run-btn").addEventListener("click", runRequest);
  $("demo-btn").addEventListener("click", runDemo);
  $("deliverable-btn").addEventListener("click", openDeliverable);
  const agentsNode = $("agents");
  if (agentsNode) {
    agentsNode.addEventListener("change", () => { agentsNode.dataset.touched = "1"; });
  }
  $("request").addEventListener("keydown", (event) => {
    if (event.key === "Enter") runRequest();
  });
  $("modal-close").addEventListener("click", closeModal);
  $("modal").addEventListener("click", (event) => {
    if (event.target === $("modal")) closeModal();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { closeModal(); closeDrawer(); }
  });
  $("drawer-btn").addEventListener("click", openDrawer);
  $("back-btn").addEventListener("click", () => {
    resetView(view.office);
    closeModal();
  });
  $("side-close").addEventListener("click", closeDrawer);
}

document.addEventListener("DOMContentLoaded", () => {
  wireUI();
  boot();
});

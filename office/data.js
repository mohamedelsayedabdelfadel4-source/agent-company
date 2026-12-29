/* ============================================================
   بيانات الشركة — مشتركة بين الاتجاهات التلاتة
   بتقرا state.json و log.json (نفس مصدر الصفحة الحالية).
   لو مفيش شبكة، بترجع لنسخة محفوظة جوه data-snapshot.js.
   ============================================================ */
(function () {
  const STATUS = {
    working: { label: "شغّال", color: "#4fbf8f" },
    waiting: { label: "مستني", color: "#d8a447" },
    done: { label: "خلّص", color: "#6a9bd8" },
    idle: { label: "واقف", color: "#79838f" },
    unhired: { label: "مش متوظف", color: "#4a5158" },
    on_leave: { label: "في إجازة", color: "#c084fc" },
  };

  const nf = new Intl.NumberFormat("en-US");

  function num(n) { return nf.format(Number(n) || 0); }

  function plural(n, one, two, few, many) {
    n = Number(n) || 0;
    if (n === 1) return one;
    if (n === 2) return two;
    if (n >= 3 && n <= 10) return n + " " + few;
    return n + " " + many;
  }

  function relTime(iso) {
    const d = new Date(iso);
    if (!iso || isNaN(d.getTime())) return "";
    const m = Math.max(0, Math.floor((Date.now() - d.getTime()) / 60000));
    if (m < 1) return "دلوقتي";
    if (m < 60) return "قبل " + plural(m, "دقيقة", "دقيقتين", "دقايق", "دقيقة");
    const h = Math.floor(m / 60);
    if (h < 24) return "قبل " + plural(h, "ساعة", "ساعتين", "ساعات", "ساعة");
    return "قبل " + plural(Math.floor(h / 24), "يوم", "يومين", "أيام", "يوم");
  }

  function clock(iso) {
    const d = new Date(iso);
    if (!iso || isNaN(d.getTime())) return "";
    return d.toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit" });
  }

  function dateLine(iso) {
    const d = new Date(iso);
    if (!iso || isNaN(d.getTime())) return "";
    return d.toLocaleDateString("ar-EG", { day: "numeric", month: "long", year: "numeric" });
  }

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  /* عنوان الـ API في مكان واحد (index.html): بروكسي pages.dev لأن workers.dev محجوب على شبكات مصرية */
  const WORKER = window.OFFICE_API || "https://agent-company-hire.mohamedelsayedabdelfadel4.workers.dev";

  async function getJSON(url) {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  }

  /* الملفات بتتقرا من الوركر الأول: كاش جيت هب بيدّي نسخة قديمة دقايق بعد أي كوميت.
     على السيرفر المحلي (run.py) المكتب هو الروت، فـ../state.json مش موجود أصلًا:
     الحالة والسجل بيتقروا من الـAPI المحلي، ودي حالة الشركة اللي على الجهاز. */
  async function getFile(name) {
    if (/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) {
      const api = name === "state.json" ? "/api/state" : name === "log.json" ? "/api/log?limit=200" : "";
      if (api) return getJSON(api);
    }
    try {
      const res = await fetch(WORKER + "/?file=" + encodeURIComponent(name) + "&t=" + Date.now(), { cache: "no-store" });
      if (res.ok) return await res.json();
    } catch (e) { /* نرجع للملف المحلي */ }
    return getJSON("../" + name + "?t=" + Date.now());
  }

  /* ملفات صغيرة من نفس الموقع: العدادات (usage.json) وآخر ٢٠ خطوة (recent.json).
     الوركر مش بيسمح بالاسمين دول، والملفين على جيت هب بيدج، فبنقراهم من
     نفس أصل الصفحة — والكاش بيتكسر بـ?t= زي باقي الملفات. */
  async function getStatic(name) {
    if (/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) {
      if (name === "recent.json") return getJSON("/api/log?limit=20");
      throw new Error("مفيش نسخة محلية");
    }
    return getJSON("../" + name + "?t=" + Date.now());
  }

  /* نسخة الاحتياط (data-snapshot.js) بتتحمّل بس لما الشبكة تفشل — مش مع كل فتح */
  async function loadSnapshot() {
    if (window.__SNAPSHOT__) return window.__SNAPSHOT__;
    await new Promise((done) => {
      const s = document.createElement("script");
      s.src = "data-snapshot.js?v=" + (document.querySelector('meta[name="build"]') || {}).content;
      s.onload = done;
      s.onerror = done;
      document.head.appendChild(s);
    });
    return window.__SNAPSHOT__ || {};
  }

  async function load() {
    /* ?t= عشان كاش جيت هب بيدّي نسخة قديمة دقيقة أو أكتر بعد أي كوميت */
    const [stateRes, usageRes, recentRes, healthRes] = await Promise.allSettled([
      getFile("state.json"),
      getStatic("usage.json"),
      getStatic("recent.json"),
      getFile("company/provider_health.json"),
    ]);
    let state = stateRes.status === "fulfilled" ? stateRes.value : null;
    const usage = usageRes.status === "fulfilled" ? usageRes.value : null;
    let log = recentRes.status === "fulfilled" ? recentRes.value : null;
    /* فحص حقيقي لكل مزوّد (company/provider_health.json): مين شغال ومين واقف وليه */
    let health = healthRes.status === "fulfilled" ? healthRes.value : {};
    if (!health || !health.providers) health = { providers: {} };
    if (!state || !log) {
      const snap = await loadSnapshot();
      if (!state) state = snap.state || null;
      if (!log) log = snap.log || {};
    }
    if (!state) throw new Error("مفيش بيانات");

    const depts = (state.departments || []).map((d) => Object.assign({}, d));
    const byId = new Map(depts.map((d) => [d.id, d]));
    /* اسم المزود بالعربي وحالته: الكارت لازم يقول مزوّده وموديله وحالته */
    const provNames = new Map(((state.providers || []) || []).map((p) => [p.id, p.name_ar || p.name || p.id]));
    const payById = new Map(((state.payroll || {}).rows || []).map((r) => [r.seat_id, r]));
    const todayKey = new Date().toISOString().slice(0, 10);
    const attToday = (state.attendance || {})[todayKey] || {};
    const attOf = (id) => (attToday.present || []).includes(id) ? "حاضر"
      : (attToday.on_leave || []).includes(id) ? "إجازة"
      : (attToday.absent || []).includes(id) ? "غايب" : "";
    const TIER = { star: "نجم ⭐", good: "كويس", watch: "تحت العين",
      probation: "تحت المراقبة", no_work: "لسه ما اتقيّمش" };
    const seats = (state.seats || []).map((s) => {
      const dept = byId.get(s.dept) || { name: "", color: "#79838f" };
      const status = s.hired === false ? "unhired" : (s.status || "idle");
      const meta = STATUS[status] || STATUS.idle;
      const provName = s.provider ? (provNames.get(s.provider) || s.provider) : "";
      const provStatus = s.provider_status === "ready" ? "جاهز"
        : s.provider_status === "needs_key" ? "محتاج مفتاح"
        : s.provider_status === "busy" ? "مزحوم مؤقتًا" : (s.provider_status || "");
      return Object.assign({}, s, {
        providerLabel: provName ? provName + (provStatus ? " · " + provStatus : "") : "",
        providerStatusLabel: provStatus,
        deptName: dept.name,
        deptColor: dept.color,
        isManager: s.manager === true,
        isHuman: s.kind === "human",
        statusKey: status,
        statusLabel: meta.label,
        statusColor: meta.color,
        genderLabel: s.gender === "male" ? "ذكر" : s.gender === "female" ? "أنثى" : "",
        tierLabel: TIER[s.hr_tier] || "",
        pay: payById.get(s.id) || null,
        attendanceToday: attOf(s.id),
      });
    });
    const bySeat = new Map(seats.map((s) => [s.id, s]));

    depts.forEach((d) => {
      d.seats = seats.filter((s) => s.dept === d.id);
      d.manager = d.seats.find((s) => s.isManager) || null;
      d.staff = d.seats.filter((s) => !s.isManager);
      d.working = d.seats.filter((s) => s.statusKey === "working").length;
      d.done = d.seats.filter((s) => s.statusKey === "done").length;
      /* أرقام القسم للتوزيع والشفافية: جاهز / محتاج مفتاح / مش بيتشغل + مزوّدين */
      d.ready = d.seats.filter((s) => s.provider_status === "ready" || s.provider_status === "busy").length;
      d.needsKey = d.seats.filter((s) => s.provider_status === "needs_key").length;
      d.noApi = d.seats.filter((s) => s.provider_status && s.provider_status !== "ready"
        && s.provider_status !== "needs_key").length;
      d.provMix = (() => {
        const m = new Map();
        d.seats.forEach((s) => { if (s.provider) m.set(s.provider, (m.get(s.provider) || 0) + 1); });
        return Array.from(m.entries()).map(([id, n]) => ({ id: id, n: n, name: provNames.get(id) || id }));
      })();
    });

    const handoffs = (state.handoffs || []).slice().reverse().map((h) => {
      const from = bySeat.get(h.from) || null;
      const to = bySeat.get(h.to) || null;
      return Object.assign({}, h, { fromSeat: from, toSeat: to });
    });

    const totals = Object.assign({
      tasks_done: 0, tasks_failed: 0, running: false, tokens_today: 0,
    }, state.totals || {});
    /* العدادات من usage.json (ملف صغير مستقل): نفس أرقام state بالحرف،
       ومصدرها واحد — قاعدة البيانات من نص ليل UTC. */
    if (usage && usage.tokens_today != null) {
      totals.tokens_today = Number(usage.tokens_today) || 0;
      totals.tokens_date = usage.date || "";
      const t = usage.tasks || {};
      if (t.tasks_done != null) totals.tasks_done = t.tasks_done;
      if (t.tasks_blocked != null) totals.tasks_blocked = t.tasks_blocked;
      if (t.tasks_failed != null) totals.tasks_failed = t.tasks_failed;
      if (t.runs_capped != null) totals.runs_capped = t.runs_capped;
    }

    return {
      raw: state, log, health, usage, depts, seats, bySeat, byId, handoffs, totals,
      hr: state.hr || {}, payroll: state.payroll || {},
      attendance: state.attendance || {},
      escalations: state.escalations || [], notices: state.notices || [],
      company: state.company || {},
      counts: {
        hired: seats.filter((s) => s.hired !== false).length,
        working: seats.filter((s) => s.statusKey === "working").length,
        waiting: seats.filter((s) => s.statusKey === "waiting").length,
        done: seats.filter((s) => s.statusKey === "done").length,
        idle: seats.filter((s) => s.statusKey === "idle").length,
        dry: (state.company || {}).mode === "dry",
      },
    };
  }

  window.OfficeData = { load, STATUS, num, plural, relTime, clock, dateLine, esc };
})();

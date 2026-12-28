"use strict";
/* لوحة التحكم: كل حاجة بتغيّر في الشركة بتمر على وركر كلاودفلير (agent-company-hire).
   المفتاح بيتخزن في المتصفح (localStorage)، ومش بيتبعت لأي حد غير الوركر.
   القراية كلها من غير مفتاح — المفتاح مطلوب بس للأكشنز. */

/* عنوان الـ API في مكان واحد (index.html) — نفس القيمة اللي data.js بيقراها */
const WORKER = window.OFFICE_API || "https://agent-company-hire.mohamedelsayedabdelfadel4.workers.dev";
const KEY_STORE = "office.hire.key";
const CTL = { settings: null, status: null, last: null, busy: false, catalog: null };

function keyGet() { try { return localStorage.getItem(KEY_STORE) || ""; } catch (e) { return ""; } }
function keySet(v) { try { localStorage.setItem(KEY_STORE, v); } catch (e) { /* مش مهم */ } }
function keyClear() { try { localStorage.removeItem(KEY_STORE); } catch (e) { /* مش مهم */ } }

/* ---------- نافذة ---------- */
function openModal(title, html) {
  document.getElementById("modal-title").textContent = title;
  const body = document.getElementById("modal-body");
  body.innerHTML = html;
  document.getElementById("modal").hidden = false;
  document.body.classList.add("modal-open");
  return body;
}
/* المفتاح اللي على الجهاز اترفض من السيرفر: بنعرض له منين يهاته بدل ما نسأله كل مرة */
let KEY_BAD = false;

/* حفظ جاري: ممنوع أي إغلاق (خلفية / Esc / ×) لحد ما يخلص */
let SAVING = false;
function modalTyped() {
  const el = document.querySelector("#modal-body input, #modal-body textarea");
  return !!(el && String(el.value || "").trim().length);
}
function closeModal(force) {
  const modal = document.getElementById("modal");
  if (!force && !modal.hidden) {
    if (SAVING) return;                       /* بنحفظ: ما تقفلش */
    if (modalTyped() && !window.confirm("تسيب من غير حفظ؟")) return;
  }
  modal.hidden = true;
  document.getElementById("modal-body").innerHTML = "";
  document.body.classList.remove("modal-open");
}

let toastTimer = null;
function toast(msg, kind) {
  const node = document.getElementById("toast");
  node.textContent = msg;
  node.className = "toast" + (kind ? " " + kind : "");
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, 5200);
}

/* ---------- النداء ---------- */
/* ملفات الريبو بتتقرا من الوركر الأول (كاش جيت هب بيأخر التحديث) */
async function fetchRepo(name, fallbackPath) {
  /* على السيرفر المحلي الأسئلة بتتقرا من الـAPI المحلي، مش من جيت هب */
  if (name === "asks" && /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) {
    const local = await fetch("/api/asks?limit=50", { cache: "no-store" });
    if (!local.ok) throw new Error(String(local.status));
    const data = await local.json();
    return Array.isArray(data) ? data : (data.asks || []);
  }
  try {
    const res = await fetch(WORKER + "/?file=" + encodeURIComponent(name) + "&t=" + Date.now(), { cache: "no-store" });
    if (res.ok) return await res.json();
  } catch (e) { /* نرجع للملف */ }
  const res = await fetch(fallbackPath + "?t=" + Date.now(), { cache: "no-store" });
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

async function workerCall(action, payload, ms) {
  const body = Object.assign({ action }, payload || {});
  const ctrl = typeof AbortController === "function" ? new AbortController() : null;
  const limit = ms || 12000;
  const timer = ctrl ? setTimeout(() => ctrl.abort(), limit) : null;
  let res;
  try {
    res = await fetch(WORKER + "/", {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-hire-key": keyGet() },
      body: JSON.stringify(body),
      signal: ctrl ? ctrl.signal : undefined,
    });
  } catch (err) {
    if (timer) clearTimeout(timer);
    const aborted = err && (err.name === "AbortError" || err.code === 20);
    return { status: 0, data: { ok: false, timeout: aborted, msg: aborted
      ? "السيرفر أخد وقت أطول من " + Math.round(limit / 1000) + " ثانية — ممكن يكون الطلب وصل فعلًا، استنى ثواني وحدّث الصفحة قبل ما تعيد."
      : "مش قادر أوصل لسيرفر الشركة — اتأكد من النت وجرّب تاني." } };
  }
  if (timer) clearTimeout(timer);
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  return { status: res.status, data: data || {} };
}

function setLast(ok, msg) {
  CTL.last = { ok, msg, at: Date.now() };
  const node = document.getElementById("last-line");
  if (node) {
    node.className = "last-line " + (ok ? "ok" : "bad");
    node.textContent = (ok ? "✓ " : "× ") + msg;
  }
}

function askKey(message) {
  return new Promise((resolve) => {
    /* النافذة اللي تحت (مفتاح مزود / توظيف) بتتحفظ بعناصرها وترجع زي ما هي،
       عشان مفتاح المزود اللي اتكتب ما يضيعش لما نطلب مفتاح المكتب */
    const modalEl = document.getElementById("modal");
    const titleEl = document.getElementById("modal-title");
    const bodyEl = document.getElementById("modal-body");
    const savedTitle = titleEl.textContent;
    const savedNodes = Array.from(bodyEl.childNodes);
    const wasOpen = !modalEl.hidden && savedNodes.length > 0;
    const body = openModal("مفتاح المكتب",
      '<p class="m-sub">' + D.esc(message || "اكتب المفتاح مرة واحدة، وهيفضل محفوظ على الجهاز ده.") + "</p>" +
      '<label class="fld"><span>المفتاح</span>' +
        '<input id="k-in" type="password" inputmode="text" autocomplete="off" placeholder="office-…"></label>' +
      '<div class="m-actions"><button class="go" id="k-save" type="button">احفظ</button>' +
        '<button class="ghost" id="k-cancel" type="button">إلغاء</button></div>' +
      '<div class="m-note">المفتاح بيتحفظ على جهازك بس، ومش بيتبعت لحد غير الوركر.</div>');
    const input = body.querySelector("#k-in");
    const done = (value) => {
      if (wasOpen) {
        titleEl.textContent = savedTitle;
        bodyEl.innerHTML = "";
        savedNodes.forEach((n) => bodyEl.appendChild(n));
        modalEl.hidden = false;
        document.body.classList.add("modal-open");
      } else {
        closeModal();
      }
      resolve(!!value);
    };
    body.querySelector("#k-save").addEventListener("click", () => {
      const value = input.value.trim();
      if (!value) { input.focus(); return; }
      keySet(value);
      done(true);
    });
    body.querySelector("#k-cancel").addEventListener("click", () => done(false));
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") body.querySelector("#k-save").click(); });
    setTimeout(() => input.focus(), 60);
  });
}

/* سطر الحالة: آخر خطأ بيبان فوق الصفحة بالوقت والفعل والحالة ونص الرد */
function showBuildPill(build) {
  const pill = document.getElementById("build-pill");
  if (!pill || !build) return;
  pill.hidden = false;
  const go = document.getElementById("build-go");
  const later = document.getElementById("build-later");
  if (go) {
    go.onclick = () => {
      const url = new URL(location.href);
      url.searchParams.set("v", build);
      location.replace(url.toString());
    };
  }
  if (later) later.onclick = () => { pill.hidden = true; };
}

function setStatus(kind, action, res) {
  const bar = document.getElementById("statusbar");
  const txt = document.getElementById("sb-txt");
  if (!bar || !txt) return;
  if (!action && !(res && res.msg)) { bar.hidden = true; return; }
  const stamp = new Date().toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const status = res && res.status ? res.status : 0;
  let host = "";
  try { host = new URL(WORKER).host; } catch (e) { host = WORKER; }
  txt.textContent = stamp + " · " + action + " · " + host + " · HTTP " + (status || "—") + " · " +
    ((res && res.msg) || "الطلب فشل");
  bar.className = "statusbar " + (kind || "");
  bar.hidden = false;
}

/* كل نداء بيمر من هنا: مهلة موحّدة، وكل فشل بيتسجل في سطر الحالة */
async function api(action, payload, ms) {
  if (!keyGet()) {
    const ok = await askKey();
    if (!ok) {
      const res = { ok: false, msg: "محتاج المفتاح الأول.", status: 0, action: action };
      setStatus("bad", action, res);
      return res;
    }
  }
  let out = await workerCall(action, payload, ms);
  if (out.status === 401) {
    /* المفتاح مش شغال: ما نمسحوش من الجهاز وما نسألش تاني — نقول له منين يهاته */
    KEY_BAD = true;
    const res = {
      ok: false, status: 401, action: action, needKey: true,
      msg: "المفتاح مش شغال — هاته من الرابط اللي معاك",
    };
    setLast(false, res.msg);
    setStatus("bad", action, res);
    if (typeof renderCtl === "function" && !document.getElementById("pane-ctl").hidden) renderCtl();
    return res;
  }
  const data = out.data || {};
  const ok = out.status >= 200 && out.status < 300 && data.ok !== false;
  const msg = data.msg || (ok ? "تم." : "فشل (HTTP " + out.status + ").");
  const res = Object.assign({ ok, msg, status: out.status, action: action }, data);
  /* 429 = «استنى شوية» مش خطأ: بنعرض عدّاد في التوست، ومش بنلوّث سطر الأخطاء */
  if (out.status === 429) return res;
  setLast(ok, msg);
  if (!ok) setStatus("bad", action, res);
  return res;
}

/* المكوّن الواحد لكل أزرار الكتابة: idle → بيتنفذ → نجاح أو فشل، ومهلة ٣٠ ثانية،
   والزرار بيرجع حالته في كل الحالات (حتى لو النداء رمى استثناء) */
async function writeAction(btn, opts) {
  const o = Object.assign({ busy: "بيتنفذ…", timeout: 30000, action: "", payload: {} }, opts || {});
  if (btn && btn.dataset && btn.dataset.busy === "1") return null;
  const label = btn ? btn.textContent : "";
  if (btn) {
    btn.dataset.busy = "1";
    btn.disabled = true;
    btn.classList.add("busy");
    btn.textContent = o.busy;
  }
  const started = Date.now();
  let out;
  try {
    out = await api(o.action, o.payload, o.timeout);
  } catch (err) {
    out = { ok: false, msg: "مش قادر أوصل للسيرفر — جرّب تاني.", status: 0, action: o.action };
    setStatus("bad", o.action, out);
  }
  const secs = ((Date.now() - started) / 1000).toFixed(1);
  if (btn) {
    btn.dataset.busy = "";
    btn.disabled = false;
    btn.classList.remove("busy");
    btn.textContent = label;
  }
  /* حد المعدل: بنعدّ الثواني بدل ما نقول «استنى شوية» ونرمي المستخدم */
  if (out && !out.ok && out.status === 429 && out.retry_after) {
    let left = Math.max(1, Math.round(out.retry_after));
    const tick = () => {
      if (left <= 0) { toast("جرّب تاني دلوقتي.", "ok"); return; }
      toast("فاضل " + left + " ثانية — جرّب تاني بعدها.");
      left -= 1;
      setTimeout(tick, 1000);
    };
    tick();
  }
  if (out && out.ok) {
    if (o.onOk) o.onOk(out, secs);
  } else if (o.onFail && !(out && out.status === 429)) {
    o.onFail(out, secs);
  }
  return out;
}
window.writeAction = writeAction;

/* ---------- ضيف موظف ---------- */
function openHire() {
  const opts = DATA.depts.map((d) =>
    '<option value="' + d.id + '">' + D.esc(d.name) + "</option>").join("");
  const providers = (CTL.catalog && CTL.catalog.providers) || [];
  const provOpts = '<option value="">بدون تحديد</option>' + providers
    .filter((p) => p.works !== false)
    .map((p) => '<option value="' + D.esc(p.id) + '">' + D.esc(p.name_ar || p.name) + "</option>").join("");
  const body = openModal("ضيف موظف",
    '<p class="m-sub">الكرسي بينزل في قسمه على طول، من غير ما تفتح جيت هب.</p>' +
    '<label class="fld"><span>الاسم</span><input id="h-name" maxlength="60" placeholder="مثال: منسّق متابعة بعد التسليم"></label>' +
    '<label class="fld"><span>الدور في سطر</span><input id="h-role" maxlength="90" placeholder="مثال: يتابع التسليمات ويرجع بالأرقام"></label>' +
    '<label class="fld"><span>القسم</span><select id="h-dept">' + opts + "</select></label>" +
    '<label class="fld"><span>المزود (اختياري)</span><select id="h-prov">' + provOpts + "</select></label>" +
    '<label class="fld"><span>الموديل</span><select id="h-model"><option value="">الافتراضي</option></select></label>' +
    '<label class="fld"><span>المهمة بالتفصيل</span><textarea id="h-duty" rows="3" maxlength="800" ' +
      'placeholder="بيعمل إيه، وبيسلّم إيه، وإزاي نعرف إنه نجح"></textarea></label>' +
    '<div class="m-actions"><button class="go" id="h-go" type="button">وظّف الكرسي</button>' +
      '<button class="ghost" id="h-cancel" type="button">إلغاء</button></div>' +
    '<div class="m-note" id="h-note"></div>');

  const note = body.querySelector("#h-note");
  const provNode = body.querySelector("#h-prov");
  const modelNode = body.querySelector("#h-model");
  const fillModels = () => {
    const spec = providers.find((p) => p.id === provNode.value);
    const list = (spec && spec.models) || [];
    modelNode.innerHTML = '<option value="">الافتراضي</option>' + list
      .map((m) => '<option value="' + D.esc(m) + '">' + D.esc(m) + "</option>").join("");
    modelNode.disabled = !spec;
  };
  provNode.addEventListener("change", fillModels);
  fillModels();
  body.querySelector("#h-cancel").addEventListener("click", closeModal);
  const btn = body.querySelector("#h-go");
  btn.addEventListener("click", async () => {
    const name = body.querySelector("#h-name").value.trim();
    const role = body.querySelector("#h-role").value.trim();
    const department = body.querySelector("#h-dept").value;
    const duty = body.querySelector("#h-duty").value.trim();
    if (!name) { note.textContent = "اكتب الاسم."; return; }
    if (!duty) { note.textContent = "اكتب الموظف بيعمل إيه."; return; }
    note.textContent = "";
    const provider = provNode.value;
    const model = modelNode.value;
    await writeAction(btn, {
      busy: "بنوظّف…",
      action: "hire",
      payload: { name, role, department, duty, provider, model },
      onOk: (o, secs) => {
        closeModal(true);
        toast(o.msg + " (" + secs + " ثانية)", "ok");
        waitForSeat(name);
      },
      onFail: (o) => { note.textContent = (o && o.msg) || "التوظيف فشل — جرّب تاني."; },
    });
  });
  setTimeout(() => { const n = body.querySelector("#h-name"); if (n) n.focus(); }, 80);
}

/* بعد أي توظيف: بنستنى الكرسي يظهر في state.json */
function waitForSeat(name) {
  const started = Date.now();
  const tick = async () => {
    try {
      const next = await D.load();
      DATA = next;
      renderHeader();
      renderPlan();
      paintSelection();
      renderTeam();
      const seat = next.seats.find((s) => s.name === name);
      if (seat) {
        select(seat.id);
        toast("«" + name + "» بقى في " + (next.byId.get(seat.dept) || {}).name + ".", "ok");
        setLast(true, "الكرسي نزل: " + name + " في " + (next.byId.get(seat.dept) || {}).name + ".");
        return;
      }
    } catch (e) { /* لسه */ }
    if (Date.now() - started < 150000) {
      setTimeout(tick, 5000);
    } else {
      toast("الطلب اتبعت بس الكرسي لسه ما ظهرش — بص عليه بعد شوية.", "bad");
    }
  };
  setTimeout(tick, 5000);
}

/* ---------- شيل موظف ---------- */
/* الكراسي الأساسية مكتوبة في company/seats.py ومش بتتشال؛ أي كرسي في
   company/seats_extra.json هو اللي اتضاف من المكتب وينفع يتشال. */
let EXTRA_IDS = new Set();

async function loadExtra() {
  try {
    const data = await fetchRepo("seats_extra", "../company/seats_extra.json");
    if (!data) return;
    EXTRA_IDS = new Set(((data && data.seats) || []).map((s) => s.id));
    if (typeof renderTeam === "function") renderTeam();
  } catch (e) { /* اللي في الحالة يكفي */ }
}

function canFire(seat) {
  if (!seat) return false;
  if (EXTRA_IDS.has(seat.id)) return true;
  return !!(seat.added_at || seat.source === "office" || seat.source === "recruit");
}

async function fireSeat(seat) {
  if (!seat) return;
  const ok = window.confirm("نشيل «" + seat.name + "» من الشركة؟ الكراسي الأساسية مش بتتشال.");
  if (!ok) return;
  const out = await writeAction(null, {
    action: "fire", payload: { seat: seat.id },
    onOk: (o) => toast(o.msg, "ok"),
    onFail: (o) => toast(o.msg, "bad"),
  });
  if (!out) return;
  if (out.ok) {
    const started = Date.now();
    const tick = async () => {
      try {
        const next = await D.load();
        DATA = next;
        renderHeader();
        renderPlan();
        paintSelection();
        renderTeam();
        if (!next.bySeat.has(seat.id)) {
          toast("«" + seat.name + "» خرج من الشركة.", "ok");
          return;
        }
      } catch (e) { /* لسه */ }
      if (Date.now() - started < 150000) setTimeout(tick, 5000);
    };
    setTimeout(tick, 5000);
  }
}

/* ---------- الترشيحات: وظّف بضغطة ---------- */
function cardNote(card, kind, text) {
  if (!card) return;
  let node = card.querySelector(".card-note");
  if (!node) {
    node = document.createElement("div");
    card.appendChild(node);
  }
  node.className = "card-note " + (kind || "");
  node.textContent = text;
}

async function hireCandidate(card, cand) {
  const btn = card.querySelector(".hire");
  if (!btn || btn.dataset.busy === "1") return;
  const out = await writeAction(btn, {
    busy: "بنوظّف…",
    action: "hire",
    payload: { candidate: cand.id },
    onOk: (o, secs) => {
      btn.textContent = "اتوظف ✓";
      cardNote(card, "ok", "اتوظف ✓ — «" + cand.name + "» اتبعت للتوظيف في " +
        (cand.dept_name || cand.dept || "") + " (" + secs + " ثانية). الكرسي بيظهر في قسمه خلال دقيقة.");
      toast("«" + cand.name + "» اتبعت للتوظيف (" + secs + " ثانية)", "ok");
      waitForSeat(cand.name);
    },
    onFail: (o) => {
      const msg = (o && o.msg) || "التوظيف فشل — جرّب تاني.";
      cardNote(card, "bad", msg);
      toast(msg, "bad");
    },
  });
  if (!out) cardNote(card, "bad", "الزرار مشغول — استنى ثانية.");
}

/* ---------- مفتاح المزود ---------- */
function openKey(providerId) {
  const spec = ((CTL.catalog && CTL.catalog.providers) || []).find((p) => p.id === providerId) || {};
  const body = openModal("مفتاح " + (spec.name_ar || providerId),
    '<p class="m-sub">المفتاح بيتشفر في الوركر وينزل على أسرار جيت هب. مش بيترجع للصفحة تاني، ' +
      "وبتشوف آخر ٤ حروف بس.</p>" +
    '<label class="fld"><span>المفتاح</span>' +
      '<input id="mk-in" type="password" autocomplete="off" spellcheck="false" placeholder="sk-…"></label>' +
    '<div class="m-actions"><button class="go" id="mk-save" type="button">احفظ المفتاح</button>' +
      '<button class="ghost" id="mk-cancel" type="button">إلغاء</button></div>' +
    '<div class="m-note" id="mk-note">' +
      (spec.key_url ? 'هات المفتاح من <a class="linkish" href="' + D.esc(spec.key_url) + '" target="_blank" rel="noopener">' + D.esc(spec.name_ar || providerId) + "</a>." : "") +
    "</div>");
  const note = body.querySelector("#mk-note");
  body.querySelector("#mk-cancel").addEventListener("click", closeModal);
  const btn = body.querySelector("#mk-save");
  const state = document.createElement("div");
  state.className = "m-note mk-state";
  note.parentNode.insertBefore(state, note);
  /* سطر مفتاح المكتب جوه النافذة: من غيره الطلب كله بيترفض 401 قبل ما يوصل للمزوّد */
  const office = document.createElement("div");
  office.className = "m-note mk-office";
  note.parentNode.insertBefore(office, note);
  const paintOffice = () => {
    const have = keyGet() && !KEY_BAD;
    office.className = "m-note mk-office " + (have ? "ok" : "bad");
    office.innerHTML = have
      ? "مفتاح المكتب مسجل على الجهاز ✓ — ده غير مفتاح المزوّد اللي بتحفظه هنا."
      : 'مفتاح المكتب مش متسجل — الصقه الأول. ' +
        '<button class="linkish" id="mk-office-btn" type="button">حط مفتاح المكتب</button>';
    const b = office.querySelector("#mk-office-btn");
    if (b) {
      b.addEventListener("click", async () => {
        const ok = await askKey("الصق مفتاح المكتب (office-…)");
        if (ok) { KEY_BAD = false; paintOffice(); }
      });
    }
  };
  paintOffice();
  const setState = (kind, text) => {
    state.className = "m-note mk-state " + kind;
    state.textContent = text;
  };
  const idle = () => {
    btn.disabled = false;
    btn.textContent = "احفظ المفتاح";
  };
  btn.addEventListener("click", async () => {
    const input = body.querySelector("#mk-in");
    const value = input.value.trim();
    if (!keyGet() || KEY_BAD) {
      setState("bad", "مفتاح المكتب مش متسجل — الصقه الأول من الزرار تحت، وبعدها احفظ مفتاح المزوّد.");
      paintOffice();
      return;
    }
    if (value.length < 8) { setState("bad", "المفتاح قصير — أقل من ٨ حروف."); return; }
    setState("", "بنبعت المفتاح للسيرفر…");
    SAVING = true;
    await writeAction(btn, {
      busy: "بيتحفظ…",
      timeout: 45000,
      action: "secret",
      payload: { provider: providerId, key: value },
      onOk: (o, secs) => {
        btn.textContent = "اتحفظ ✓";
        setState("ok", "اتحفظ ✓" + (o.masked ? " · آخر ٤: " + o.masked : "") + " (" + secs + " ثانية)");
        SAVING = false;
        setTimeout(() => {
          closeModal(true);   /* النجاح بس هو اللي بيقفل */
          toast(o.msg + " (" + secs + " ثانية)", "ok");
          renderCtl();
        }, 1200);
      },
      /* الفشل: النافذة تفضل مفتوحة والمفتاح ما يتمسحش من الخانة */
      onFail: (o) => {
        SAVING = false;
        if (o && o.needKey) {
          KEY_BAD = true;
          setState("bad", "مفتاح المكتب مش شغال — الصقه من الزرار تحت. ده مش عيب في مفتاح المزوّد.");
          paintOffice();
          return;
        }
        setState("bad", (o && o.msg) || "الحفظ فشل — جرّب تاني.");
      },
    });
    SAVING = false;
  });
  setTimeout(() => { const n = body.querySelector("#mk-in"); if (n) n.focus(); }, 80);
}

/* ---------- قرار على اقتراح ---------- */
async function decideProposal(id, decision, btn) {
  const card = btn ? btn.closest(".card") : null;
  const buttons = btn ? Array.from(btn.parentNode.querySelectorAll("[data-decide]")) : [];
  buttons.forEach((b) => { b.disabled = true; });
  const out = await writeAction(btn, {
    busy: decision === "approve" ? "بنوافق…" : "بنرفض…",
    action: "decide",
    payload: { id: id, decision: decision },
    onOk: async (o, secs) => {
      toast(o.msg + " (" + secs + " ثانية)", "ok");
      if (card) cardNote(card, "ok", o.msg + " (" + secs + " ثانية)");
      try {
        DATA = await D.load();
        renderProps();
      } catch (e) {
        buttons.forEach((b) => { b.disabled = false; });
      }
    },
    onFail: (o) => {
      buttons.forEach((b) => { b.disabled = false; });
      const msg = (o && o.msg) || "الطلب فشل — جرّب تاني.";
      if (card) cardNote(card, "bad", msg);
      toast(msg, "bad");
    },
  });
  if (!out) buttons.forEach((b) => { b.disabled = false; });
}

/* ---------- تبويب التحكم ---------- */
const SETTING_ROWS = [
  { key: "model", label: "الموديل الأساسي", hint: "الموديل اللي الشركة بتكتب وتراجع بيه.", type: "text" },
  { key: "model_ladder", label: "الموديلات البديلة", hint: "لو الأساسي مشغول أو واقع، بتجرب اللي بعده بالترتيب (بينهم فاصلة).", type: "ladder" },
  { key: "caps.per_day", label: "حد التوكن اليومي", hint: "أقصى توكن في اليوم للشركة كلها. صفر = مفتوح.", type: "number" },
  { key: "caps.per_agent", label: "سقف الكرسي", hint: "أقصى توكن لموظف واحد في المهمة.", type: "number" },
  { key: "caps.per_request", label: "سقف الطلب الواحد", hint: "أقصى طول رد واحد.", type: "number" },
  { key: "candidates", label: "عدد الموظفين في التشغيل", hint: "كام موظف بيشتغلوا على المهمة الواحدة (١–٤).", type: "number" },
  { key: "daily_review", label: "المراجعة اليومية", hint: "مدير المنتج يراجع النهاردة ويقترح حاجة واحدة.", type: "bool" },
  { key: "dry_run", label: "وضع التجربة", hint: "ردود من قوالب محلية من غير أي مفتاح — للتجربة بس.", type: "bool" },
  { key: "autohire.enabled", label: "التوظيف التلقائي", hint: "الشركة توظّف كرسي لوحدها لو لقيت فجوة حقيقية ومزوّد مجاني جاهز.", type: "bool" },
  { key: "autohire.per_run", label: "كراسي في التشغيل", hint: "أقصى عدد كراسي تتوظف في التشغيل الواحد (١–٣).", type: "number" },
  { key: "autohire.max_total", label: "أقصى عدد كراسي", hint: "سقف التوظيف التلقائي كله. صفر = مفيش توظيف تلقائي.", type: "number" },
  { key: "autohire.free_only", label: "مجاني بس", hint: "يوظّف على المزوّدين المجانيين بس، مش المدفوع.", type: "bool" },
  { key: "autohire.min_score", label: "أقل درجة فجوة", hint: "الفجوة لازم تاخد الدرجة دي على ١٠٠ عشان تستاهل كرسي جديد.", type: "number" },
];

function getPath(obj, path) {
  return path.split(".").reduce((acc, k) => (acc == null ? acc : acc[k]), obj);
}

async function loadSettings() {
  try {
    return await fetchRepo("settings", "../settings.json");
  } catch (e) { /* نحاول من الحالة */ }
  return (DATA.raw && DATA.raw.settings) || {};
}

async function loadStatus() {
  try {
    const res = await fetch(WORKER + "/?t=" + Date.now(), { cache: "no-store" });
    if (res.ok) return await res.json();
  } catch (e) { /* مش متاح */ }
  return null;
}

function agoText(iso) {
  if (!iso) return "—";
  return D.relTime(iso);
}

async function renderCtl() {
  const box = document.getElementById("ctl");
  box.innerHTML = '<div class="empty">بنجهّز التحكم…</div>';
  const [settings, status] = await Promise.all([loadSettings(), loadStatus()]);
  CTL.settings = settings;
  CTL.status = status;

  const run = status && status.last_company_run;
  const sched = status ? status.schedule : null;
  const ladder = Array.isArray(settings.model_ladder) ? settings.model_ladder.join(", ") : (settings.model_ladder || "");

  let html = "";
  /* مفتاح المكتب: حالة ظاهرة دايم + زرار، عشان ما يتلخبطش مع مفاتيح المزوّدين */
  const haveOfficeKey = !!keyGet();
  html += '<div class="ctl-sec"><div class="eyebrow sub">مفتاح المكتب</div>' +
    '<div class="ctl-row"><div class="ctl-l"><b>' +
      (haveOfficeKey && !KEY_BAD ? "مسجل على الجهاز ✓" : (KEY_BAD ? "مرفوض — محتاج مفتاح جديد" : "مش مسجل")) +
      "</b><small>مفتاح المكتب بيفتح أزرار التحكم كلها، وهو حاجة تانية خالص غير مفاتيح المزوّدين اللي تحت. " +
      "بيتحفظ على جهازك وبيفضل بعد الريفريش.</small></div>" +
    '<button class="ctl-btn" id="office-key-btn" type="button">حط مفتاح المكتب</button></div>' +
    (haveOfficeKey ? '<div class="ctl-note">لو المفتاح اتغير، امسحه من هنا وحط الجديد: ' +
      '<button class="linkish" id="forget-key" type="button">امسح مفتاح المكتب</button></div>' : "") +
    "</div>";
  html += '<div class="ctl-sec"><div class="eyebrow sub">التشغيل</div>';
  html += '<div class="ctl-run">' +
    '<button class="ctl-btn primary" id="run-now" type="button">شغّل الشركة</button>' +
    '<button class="ctl-btn" id="run-review" type="button">راجع النهاردة</button>' +
  "</div>";
  html += '<div class="ctl-row"><div class="ctl-l"><b>الجدول التلقائي</b>' +
    '<small>الشركة بتشتغل لوحدها كل ساعة. لو وقفته، مفيش تشغيل غير لما تدوس «شغّل الشركة».</small></div>' +
    '<button class="switch ' + (sched ? "on" : "") + '" id="sched-sw" type="button" ' +
    'aria-pressed="' + (sched ? "true" : "false") + '"><i></i><span>' + (sched ? "شغال" : "واقف") + "</span></button></div>";
  if (run) {
    html += '<div class="ctl-note">آخر تشغيل: ' + D.esc(agoText(run.created_at)) + " · " +
      D.esc(run.conclusion === "success" ? "نجح" : (run.status === "in_progress" ? "شغال دلوقتي" : (run.conclusion || run.status))) + "</div>";
  }
  html += "</div>";

  html += '<div class="ctl-sec"><div class="eyebrow sub">الإعدادات</div>';
  SETTING_ROWS.forEach((row) => {
    const raw = getPath(settings, row.key);
    if (row.type === "bool") {
      html += '<div class="ctl-row"><div class="ctl-l"><b>' + row.label + "</b><small>" + row.hint + "</small></div>" +
        '<button class="switch ' + (raw ? "on" : "") + '" data-bool="' + row.key + '" type="button" ' +
        'aria-pressed="' + (raw ? "true" : "false") + '"><i></i><span>' + (raw ? "شغال" : "واقف") + "</span></button></div>";
    } else {
      const value = row.type === "ladder" ? ladder : (raw == null ? "" : String(raw));
      html += '<label class="ctl-row fld-inline"><span class="ctl-l"><b>' + row.label + "</b><small>" + row.hint + "</small></span>" +
        '<input data-set="' + row.key + '" value="' + D.esc(value) + '" ' +
        (row.type === "number" ? 'inputmode="numeric" type="number" ' : 'type="text" ') + "></label>";
    }
  });
  const extra = Object.keys(settings).filter((k) =>
    ["model", "model_ladder", "caps", "candidates", "daily_review", "dry_run", "autohire", "updated_at", "updated_by"].indexOf(k) < 0);
  if (extra.length) {
    html += '<div class="ctl-note">باقي المفاتيح في الملف: ' + D.esc(extra.join("، ")) + "</div>";
  }
  html += '<div class="ctl-run"><button class="ctl-btn primary" id="save-set" type="button">حفظ التعديلات</button></div>';
  if (settings.updated_by) {
    html += '<div class="ctl-note">آخر تعديل: ' + D.esc(settings.updated_by) + "</div>";
  }
  html += "</div>";

  html += '<div class="ctl-sec"><div class="eyebrow sub">المزودين</div>';
  /* كل مزوّدين الكتالوج لازم يبانوا: قايمة الحالة بتتحدّث مع التشغيل بس،
     فبنضم ليها أي مزوّد في الكتالوج لسه ما وصلش (زي المزوّد التجريبي) */
  const fromState = (DATA.raw && DATA.raw.providers) || [];
  const seenIds = new Set(fromState.map((p) => p && p.id));
  const fromCatalog = ((CTL.catalog && CTL.catalog.providers) || [])
    .filter((p) => p && p.id && !seenIds.has(p.id))
    .map((p) => Object.assign({}, p, { status: "needs_key" }));
  const providers = fromState.concat(fromCatalog);
  if (!providers.length) {
    html += '<div class="ctl-note">مفيش كتالوج مزودين في الحالة لسه.</div>';
  }
  providers.forEach((p) => {
    const spec = ((CTL.catalog && CTL.catalog.providers) || []).find((x) => x.id === p.id) || {};
    const models = p.models || spec.models || [];
    const saved = (settings.providers && settings.providers[p.id]) || {};
    const current = saved.model || p.model || spec.default_model || "";
    const hasKey = !!saved.key_last4;
    /* مزوّد مالوش مفتاح أصلًا (زي كيوه) ما ينفعش نحط له مفتاح: بنخفي الزرار واللينك */
    const keyEnv = String(p.key_env || spec.key_env || "").trim();
    const keyUrl = String(p.key_url || spec.key_url || "").trim();
    const status = hasKey ? "متصل"
      : p.status === "ready" ? "جاهز"
      : p.status === "needs_key" ? "محتاج مفتاح"
      : p.works === false ? "مش بيتشغل" : "مش متاح";
    const last4 = hasKey
      ? "آخر ٤: " + saved.key_last4 + (saved.key_updated ? " · اتحفظ " + D.relTime(saved.key_updated) : "")
      : "";
    html += '<div class="ctl-prov"><div class="ctl-l"><b>' + D.esc(p.name_ar || p.name) +
      ' <span class="pstat ' + D.esc(hasKey ? "ready" : (p.status || "")) + '">' + D.esc(status) + "</span></b>" +
      "<small>" + D.esc(p.notes_ar || "") + "</small>" +
      (last4 ? '<small class="mask">' + D.esc(last4) + "</small>" : "") +
      (keyUrl ? '<small><a class="linkish" href="' + D.esc(keyUrl) + '" target="_blank" rel="noopener">هات المفتاح من هنا</a></small>' : "") +
      "</div>" +
      (p.works === false
        ? '<span class="nowork">مينفعش موظف</span>'
        : '<select class="prov-model" data-provider="' + D.esc(p.id) + '">' +
            models.map((m) => '<option value="' + D.esc(m) + '"' + (m === current ? " selected" : "") + ">" + D.esc(m) + "</option>").join("") +
          "</select>") +
      /* زرار المفتاح لكل مزوّد عنده مكان للمفتاح: حتى اللي مينفعش موظف (زي test) بتحفظ عليه للتجربة */
      (keyEnv
        ? '<button class="key-btn" type="button" data-key="' + D.esc(p.id) + '">' + (saved.key_last4 ? "استبدل" : "حط المفتاح") + "</button>"
        : "") +
      "</div>";
  });
  html += "</div>";

  html += '<div class="ctl-sec"><div class="eyebrow sub">الطلبات في الطابور</div>';
  let tasks = [];
  try { tasks = await fetchRepo("tasks", "../tasks.json"); } catch (e) { tasks = []; }
  if (!Array.isArray(tasks) || !tasks.length) {
    html += '<div class="ctl-note">الطابور فاضي.</div>';
  } else {
    const open = tasks.filter((t) => t.status === "pending");
    html += '<div class="ctl-note">' + D.num(open.length) + " مستنية · " +
      D.num(tasks.length - open.length) + " خلصت. اكتب مهمة من صندوق «اسأل الشركة» واختار «مهمة للطابور».</div>";
    html += tasks.slice(-5).reverse().map((t) => {
      const st = t.status === "done" ? "خلصت" : t.status === "pending" ? "مستنية" : t.status;
      return '<div class="task-row"><span class="tstat ' + D.esc(t.status) + '">' + D.esc(st) + "</span>" +
        '<span class="ttext">' + D.esc(t.request || "") + "</span>" +
        '<span class="tid">' + D.esc(t.id || "") + "</span></div>";
    }).join("");
  }
  html += "</div>";

  html += '<div class="ctl-sec"><div class="eyebrow sub">آخر نتيجة</div>' +
    '<div class="last-line" id="last-line">' +
    (CTL.last ? (CTL.last.ok ? "✓ " : "× ") + D.esc(CTL.last.msg) : "لسه مفيش أكشن من الجهاز ده.") +
    "</div>";
  html += "</div>";

  box.innerHTML = html;

  box.querySelector("#run-now").addEventListener("click", (ev) => runAction(ev.target, "run", "شغّل الشركة"));
  box.querySelector("#run-review").addEventListener("click", (ev) => runAction(ev.target, "review", "راجع النهاردة"));
  box.querySelector("#sched-sw").addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    const next = btn.getAttribute("aria-pressed") !== "true";
    await writeAction(btn, {
      busy: "…",
      action: "schedule",
      payload: { on: next },
      onOk: (o) => {
        btn.classList.toggle("on", next);
        btn.setAttribute("aria-pressed", next ? "true" : "false");
        btn.querySelector("span").textContent = next ? "شغال" : "واقف";
        toast(o.msg, "ok");
      },
      onFail: (o) => toast((o && o.msg) || "مش قادر أغير الجدول — جرّب تاني.", "bad"),
    });
  });
  box.querySelectorAll("[data-bool]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const on = btn.getAttribute("aria-pressed") !== "true";
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.querySelector("span").textContent = on ? "شغال" : "واقف";
    });
  });
  box.querySelectorAll("[data-key]").forEach((btn) => {
    btn.addEventListener("click", () => openKey(btn.getAttribute("data-key")));
  });
  box.querySelector("#save-set").addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    const payload = { action: "settings", caps: {} };
    box.querySelectorAll("[data-set]").forEach((input) => {
      const key = input.getAttribute("data-set");
      if (key.indexOf("autohire.") === 0) return; /* بيتجمع تحت مفتاح autohire */
      if (key === "caps.per_day" || key === "caps.per_agent" || key === "caps.per_request") {
        payload.caps[key.split(".")[1]] = input.value;
      } else if (key === "model_ladder") {
        payload.model_ladder = input.value;
      } else {
        payload[key] = input.value;
      }
    });
    box.querySelectorAll("[data-bool]").forEach((node) => {
      const key = node.getAttribute("data-bool");
      if (key.indexOf("autohire.") === 0) return;
      payload[key] = node.getAttribute("aria-pressed") === "true";
    });
    /* التوظيف التلقائي: خمس قيم تحت مفتاح واحد في settings.json */
    const auto = {};
    ["enabled", "free_only"].forEach((k) => {
      const node = box.querySelector('[data-bool="autohire.' + k + '"]');
      if (node) auto[k] = node.getAttribute("aria-pressed") === "true";
    });
    ["per_run", "max_total", "min_score"].forEach((k) => {
      const node = box.querySelector('[data-set="autohire.' + k + '"]');
      if (node) auto[k] = node.value;
    });
    if (Object.keys(auto).length) payload.autohire = auto;
    const provPayload = {};
    box.querySelectorAll("[data-provider]").forEach((node) => {
      provPayload[node.getAttribute("data-provider")] = { model: node.value };
    });
    if (Object.keys(provPayload).length) payload.providers = provPayload;
    await writeAction(btn, {
      busy: "بنحفظ…",
      action: "settings",
      payload: payload,
      onOk: (o, secs) => {
        toast(o.msg + " (" + secs + " ثانية)", "ok");
        if (o.settings) CTL.settings = o.settings;
        renderCtl();
      },
      onFail: (o) => toast((o && o.msg) || "الحفظ فشل — جرّب تاني.", "bad"),
    });
  });
  const forget = box.querySelector("#forget-key");
  if (forget) forget.addEventListener("click", () => { keyClear(); KEY_BAD = false; renderCtl(); toast("اتمسح من الجهاز.", "ok"); });
  const officeBtn = box.querySelector("#office-key-btn");
  if (officeBtn) {
    officeBtn.addEventListener("click", async () => {
      const ok = await askKey("الصق مفتاح المكتب (office-…). ده مش مفتاح مزوّد.");
      if (ok) { KEY_BAD = false; renderCtl(); toast("مفتاح المكتب اتحدث على الجهاز.", "ok"); }
    });
  }
}

async function runAction(btn, action, label) {
  await writeAction(btn, {
    busy: "بيبدأ…",
    action: action,
    payload: {},
    onOk: (o, secs) => toast(o.msg + " (" + secs + " ثانية)", "ok"),
    onFail: (o) => toast((o && o.msg) || (label + " فشل — جرّب تاني."), "bad"),
  });
}


/* ---------- المحادثة مع الشركة ---------- */
const CHAT = { asks: [], busy: false, open: false, seat: "" };

async function loadAsks() {
  try {
    const data = await fetchRepo("asks", "../asks.json");
    CHAT.asks = Array.isArray(data) ? data : [];
  } catch (e) { /* لسه */ }
}

function mdLite(text) {
  const safe = D.esc(String(text || ""));
  return safe
    .replace(/^#{1,4}\s*(.+)$/gm, "<b>$1</b>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|\s)\*([^*\n]+)\*/g, "$1$2")
    .replace(/^-\s+/gm, "• ")
    .replace(/\n{2,}/g, "<br><br>")
    .replace(/\n/g, "<br>");
}

function chatOpen(open, seat) {
  CHAT.open = open;
  if (seat !== undefined) CHAT.seat = seat || "";
  document.getElementById("chat").hidden = !open;
  document.body.classList.toggle("chat-open", open);
  if (open) {
    /* واحد بس مفتوح: المحادثة تقفل شيت المكتب */
    document.getElementById("rail").classList.remove("open");
    document.body.classList.remove("sheet-open");
    renderChat();
  }
}

function askMeta(a) {
  const dept = a.dept ? ((DATA.byId.get(a.dept) || {}).name || a.dept) : "";
  const seat = a.seat ? ((DATA.bySeat.get(a.seat) || {}).name || a.seat) : "";
  return a.route === "manager" ? "المدير وزّع" : a.route === "dept" ? ("قسم " + dept) : ("كرسي " + seat);
}

function askStatus(a) {
  if (a.status === "queued") return '<span class="chat-status">في الطابور…</span>';
  if (a.status === "running") return '<span class="chat-status">بيتكتب…</span>';
  if (a.status === "failed") return '<span class="chat-status">فشل</span>';
  return "";
}

function renderAsk(a) {
  const tasks = a.tasks || [];
  const gaps = a.gaps || [];
  const rows = tasks.map((t) => {
    const who = t.seat_name || t.seat_id || "";
    const dept = t.dept_name || t.dept || "";
    return '<div class="dist">' + D.esc(dept) + (who ? " ← " + D.esc(who) : "") + "</div>";
  }).join("");
  const gapRows = gaps.map((g) =>
    '<div class="gap">الجزء «' + D.esc(g.title || "") + "» مفيش له كرسي: " + D.esc(g.reason || "") + "</div>").join("");
  return '<div class="msg me"><div class="bubble">' + D.esc(a.question) + '</div><div class="meta">' +
      D.esc(askMeta(a)) + " · " + D.relTime(a.asked_at) + "</div></div>" +
    '<div class="msg them"><div class="bubble">' +
      (a.answer ? mdLite(a.answer) : (a.error ? "حصل خطأ: " + D.esc(a.error) : "لسه بيرد…")) +
      "</div>" + rows + gapRows +
      '<div class="meta">' + askStatus(a) + (a.tokens ? D.num(a.tokens) + " توكن" : "") + "</div></div>";
}

function renderChat() {
  const body = document.getElementById("chat-body");
  const title = document.getElementById("chat-title");
  if (CHAT.seat) {
    const seat = DATA.bySeat.get(CHAT.seat);
    title.textContent = "شات " + ((seat && seat.name) || CHAT.seat);
    const history = ((DATA.raw && DATA.raw.seat_chats) || {})[CHAT.seat] || [];
    const asks = CHAT.asks.filter((a) => a.route === "seat" && a.seat === CHAT.seat);
    const items = history.map((h) => ({
      question: h.question, answer: h.answer, status: "done", asked_at: h.at || h.asked_at,
      route: "seat", seat: CHAT.seat, tasks: [], gaps: [], tokens: 0,
    })).concat(asks);
    if (!items.length) {
      body.innerHTML = '<div class="empty">مفيش كلام بينك وبين «' + D.esc((seat && seat.name) || "") +
        "» لسه. اكتب سؤالك تحت.</div>";
      return;
    }
    body.innerHTML = items.map(renderAsk).join("");
    body.scrollTop = body.scrollHeight;
    return;
  }
  title.textContent = "المحادثة";
  if (!CHAT.asks.length) {
    body.innerHTML = '<div class="empty">مفيش أسئلة لسه. اكتب سؤالك تحت واختار الوجهة.</div>';
    return;
  }
  body.innerHTML = CHAT.asks.slice(-6).map(renderAsk).join("");
  body.scrollTop = body.scrollHeight;
}

async function sendAsk(question, route, seat, dept) {
  if (CHAT.busy) return;
  const text = String(question || "").trim();
  if (!text) { toast("اكتب السؤال الأول.", "bad"); return; }
  if (route === "seat" && !seat) { toast("اختار كرسي من المخطط الأول.", "bad"); return; }
  CHAT.busy = true;
  chatOpen(true, route === "seat" ? seat : "");
  const out = await api("ask", { question: text, route, seat, dept });
  CHAT.busy = false;
  if (!out.ok) { toast(out.msg, "bad"); return; }
  toast(out.msg, "ok");
  const askId = out.id || "";
  const started = Date.now();
  const tick = async () => {
    await loadAsks();
    renderChat();
    const mine = askId ? CHAT.asks.find((a) => a.id === askId) : null;
    if (mine && (mine.status === "done" || mine.status === "failed")) {
      CHAT.busy = false;
      if (mine.status === "failed") toast("السؤال فشل: " + (mine.error || "من غير سبب واضح"), "bad");
      return;
    }
    if (Date.now() - started < 480000) setTimeout(tick, 6000);
    else { CHAT.busy = false; toast("السؤال لسه بيتنفّذ — الرد هيظهر هنا أول ما يخلص.", "bad"); }
  };
  setTimeout(tick, 6000);
}

function wireChat() {
  document.getElementById("chat-close").addEventListener("click", () => chatOpen(false));
  const routeNode = document.getElementById("route");
  const deptNode = document.getElementById("route-dept");
  deptNode.innerHTML = DATA.depts.map((d) => '<option value="' + d.id + '">' + D.esc(d.name) + "</option>").join("");
  routeNode.addEventListener("change", () => {
    deptNode.hidden = routeNode.value !== "dept";
  });
  const submit = () => {
    const route = routeNode.value;
    const input = document.getElementById("req");
    const question = input.value.trim();
    if (!question) { input.focus(); return; }
    if (route === "task") {
      input.value = "";
      api("task", { request: question }).then((out) => {
        toast(out.msg, out.ok ? "ok" : "bad");
        if (out.ok) renderCtl();
      });
      return;
    }
    const seat = route === "seat" ? selected : "";
    if (route === "seat" && !seat) { toast("دوس على كرسي في المخطط الأول.", "bad"); return; }
    input.value = "";
    sendAsk(question, route, seat, route === "dept" ? deptNode.value : "");
  };
  document.getElementById("go").addEventListener("click", submit);
  document.getElementById("req").addEventListener("keydown", (ev) => { if (ev.key === "Enter") submit(); });
  document.getElementById("chat-send").addEventListener("click", () => {
    const node = document.getElementById("chat-in");
    const q = node.value.trim();
    if (!q) return;
    node.value = "";
    /* المحادثة المفتوحة على كرسي بتكلم الكرسي ده نفسه، مش آخر كرسي اتداس عليه
       في المخطط، و«مهمة للطابور» مش مسار سؤال أصلًا فبيروح للمدير. */
    if (CHAT.seat) { sendAsk(q, "seat", CHAT.seat, ""); return; }
    const route = routeNode.value === "task" ? "manager" : routeNode.value;
    sendAsk(q, route, route === "seat" ? selected : "", route === "dept" ? deptNode.value : "");
  });
  loadAsks().then(renderChat);
}

function askSeat(seat) {
  if (!seat) return;
  document.getElementById("route").value = "seat";
  document.getElementById("route-dept").hidden = true;
  chatOpen(true, seat.id);
  const node = document.getElementById("chat-in");
  if (node) { node.value = ""; node.focus(); }
}

/* ---------- ربط ---------- */
function initControl() {
  document.getElementById("add-btn").addEventListener("click", openHire);
  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("modal").addEventListener("click", (ev) => {
    if (ev.target === document.getElementById("modal")) closeModal();
  });
  window.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeModal(); });
  const sbx = document.getElementById("sb-x");
  if (sbx) sbx.addEventListener("click", () => { document.getElementById("statusbar").hidden = true; });

  /* كسر الكاش: جيت هب بيدّي max-age=600، فممكن الصفحة تفضل على نسخة قديمة ١٠ دقايق.
     بنقرا رقم البناء من الوركر (no-store): لو المنشور أحدث، ريفريش واحد بالنسخة الجديدة. */
  (async () => {
    try {
      const mine = (document.querySelector('meta[name="build"]') || {}).content || "";
      const res = await fetch(WORKER + "/?file=build.json&t=" + Date.now(), { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      const line = document.getElementById("build-line");
      if (line) {
        line.textContent = "نسخة " + (data.build || mine) +
          (data.at ? " · آخر تحديث " + D.clock(data.at) : "");
      }
      const same = data.build && mine && data.build === mine;
      if (same) { try { sessionStorage.removeItem("office.build.reload"); } catch (e) { /* مش مهم */ } }
      if (data.build && mine && data.build !== mine) {
        const el = document.activeElement;
        const typing = !!(el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));
        const modalOpen = !document.getElementById("modal").hidden;
        if (typing || modalOpen) {
          /* فيه نافذة أو كتابة جارية: ما نعملش ريفريش لوحدنا، نعرض زرار */
          showBuildPill(data.build);
        } else if (!sessionStorage.getItem("office.build.reload")) {
          sessionStorage.setItem("office.build.reload", "1");
          const url = new URL(location.href);
          url.searchParams.set("v", data.build);
          location.replace(url.toString());
        }
      }
    } catch (e) { /* مش مهم */ }
  })();

  /* التبويب */
  document.querySelectorAll(".tab").forEach((node) => {
    if (node.getAttribute("data-tab") === "ctl") {
      node.addEventListener("click", () => { renderCtl(); });
    }
  });
  if (!document.getElementById("pane-ctl").hidden) renderCtl();
  loadExtra();
  wireChat();
  fetchRepo("providers", "../company/providers.json")
    .then((data) => { CTL.catalog = data; })
    .catch(() => { /* الكتالوج مش حرج */ });
}

(function waitForBoot() {
  if (typeof DATA !== "undefined" && DATA && typeof switchTab === "function") {
    initControl();
  } else {
    setTimeout(waitForBoot, 120);
  }
})();

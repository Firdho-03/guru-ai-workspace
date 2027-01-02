let currentUser = null;
let currentEditingId = null;
let currentEditingData = null;
let currentEditorDetail = null;
let returnTabAfterProfileSave = null;
let deferredPrompt = null;
let allDocumentsCache = [];
let activeHistoryFilter = "all";

const TAB_TITLES = {
  dashboard: "Dashboard",
  paket: "Paket Ajar 1-Klik (.zip)",
  semester: "Satu Semester (ATP–Rapor)",
  rpp: "Modul Ajar / RPP",
  soal: "Bank Soal & Kisi-Kisi",
  ppt: "Presentasi PPT",
  modules: "Pustaka Modul (OCR)",
  history: "Riwayat & Editor",
  profile: "Pengaturan Kop & Identitas",
};

// ================= TEMA BOOTSTRAP 5.3 =================
function applyTheme(theme) {
  document.documentElement.setAttribute("data-bs-theme", theme);
  localStorage.setItem("guru_ai_theme", theme);
  document.querySelectorAll(".js-theme-icon").forEach((icon) => {
    icon.className = theme === "dark" ? "bi bi-sun js-theme-icon" : "bi bi-moon-stars js-theme-icon";
  });
}

applyTheme(localStorage.getItem("guru_ai_theme") || "light");

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-bs-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
}

// ================= PWA SERVICE WORKER =================
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredPrompt = e;
  document.getElementById("installBtn").classList.remove("d-none");
});
document.getElementById("installBtn").addEventListener("click", async () => {
  if (!deferredPrompt) return;
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null;
  document.getElementById("installBtn").classList.add("d-none");
});

// ================= HELPERS & TOAST =================
function showAlert(msg, type = "ok") {
  const toastEl = document.getElementById("appToast");
  const bodyEl = document.getElementById("appToastBody");
  toastEl.classList.remove("text-bg-success", "text-bg-danger", "text-bg-primary");
  toastEl.classList.add(type === "error" ? "text-bg-danger" : "text-bg-success");
  bodyEl.textContent = msg;
  bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 5000 }).show();
}

function showAuthAlert(msg, type = "error") {
  const el = document.getElementById("authAlert");
  el.textContent = msg;
  el.className = `alert py-2 small ${type === "error" ? "alert-danger" : "alert-success"}`;
}

function clearAuthAlert() {
  const el = document.getElementById("authAlert");
  el.className = "alert d-none py-2 small";
  el.textContent = "";
}

function escapeHtml(str) {
  return String(str || "").replace(/[&<>"']/g, (m) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[m]));
}

function docTypeBadge(type) {
  if (type === "soal") return `<span class="badge text-bg-success">SOAL</span>`;
  if (type === "ppt") return `<span class="badge text-bg-warning">PPT</span>`;
  if (type === "paket") return `<span class="badge text-bg-primary">PAKET ZIP</span>`;
  if (type === "atp") return `<span class="badge text-bg-info">ATP</span>`;
  if (type === "prota") return `<span class="badge text-bg-info">PROTA</span>`;
  if (type === "promes") return `<span class="badge text-bg-info">PROMES</span>`;
  if (type === "rapor") return `<span class="badge text-bg-danger">RAPOR</span>`;
  if (type === "semester") return `<span class="badge text-bg-primary">PAKET SEMESTER</span>`;
  return `<span class="badge text-bg-secondary">RPP</span>`;
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    showLanding();
    openAuthModal("login", "Sesi Anda telah berakhir. Silakan masuk kembali.");
    throw new Error("Sesi berakhir.");
  }
  return res;
}

async function waitForJob(jobId, onMessage) {
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const res = await apiFetch(`/api/jobs/${jobId}`);
    const job = await res.json();
    if (!res.ok) throw new Error(job.detail || "Status pekerjaan tidak ditemukan.");
    if (onMessage && job.message) onMessage(job.message);
    if (job.status === "done") return job.result;
    if (job.status === "error") throw new Error(job.error || "Pekerjaan gagal diproses.");
  }
}

// ================= LANDING & AUTH MODAL =================
function getAuthModal() {
  return bootstrap.Modal.getOrCreateInstance(document.getElementById("authModal"));
}

function showLanding() {
  currentUser = null;
  currentEditingId = null;
  currentEditingData = null;
  document.getElementById("appShell").classList.remove("visible");
  document.getElementById("landingView").classList.add("visible");
}

function openAuthModal(mode = "login", notice = "") {
  switchAuthMode(mode);
  if (notice) showAuthAlert(notice, "error");
  getAuthModal().show();
}

function closeAuthModal() {
  getAuthModal().hide();
  clearAuthAlert();
}

function switchAuthMode(mode) {
  clearAuthAlert();
  const isLogin = mode === "login";
  document.getElementById("loginForm").classList.toggle("d-none", !isLogin);
  document.getElementById("registerForm").classList.toggle("d-none", isLogin);
  document.getElementById("tabLoginBtn").classList.toggle("active", isLogin);
  document.getElementById("tabRegisterBtn").classList.toggle("active", !isLogin);
  document.getElementById("authHeading").textContent = isLogin ? "Masuk ke Ruang Kerja" : "Buat Akun Guru";
  document.getElementById("authSubheading").textContent = isLogin
    ? "Akses pustaka modul, kop surat, dan arsip perangkat ajar Anda."
    : "Setiap akun memiliki kop surat, cache OCR, dan riwayat dokumen terpisah.";
}

function enterWorkspace(user) {
  currentUser = user;
  closeAuthModal();
  document.getElementById("landingView").classList.remove("visible");
  document.getElementById("appShell").classList.add("visible");

  const initials = (user.full_name || "G").trim().slice(0, 1).toUpperCase();
  document.getElementById("topbarAvatar").textContent = initials;
  document.getElementById("topbarUserName").textContent = user.full_name;
  document.getElementById("dropdownUserName").textContent = user.full_name;
  document.getElementById("dropdownUserEmail").textContent = user.email;
  document.getElementById("dashGreeting").textContent = `Selamat datang, ${user.full_name}`;

  const dateText = new Date().toLocaleDateString("id-ID", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
  document.getElementById("dashDateSubtitle").textContent =
    `${dateText} · Ringkasan arsip modul, perangkat ajar, dan status router AI.`;

  ["paketResultCard", "rppResultCard", "soalResultCard", "pptResultCard",
   "editorRppCard", "editorSoalCard", "editorPptCard"]
    .forEach((id) => document.getElementById(id).classList.add("d-none"));

  switchTab("dashboard");
}

async function checkAuthStatus() {
  try {
    const res = await fetch("/api/auth/me");
    if (!res.ok) return showLanding();
    const data = await res.json();
    enterWorkspace(data.user);
  } catch {
    showLanding();
  }
}

document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  const btn = document.getElementById("loginSubmitBtn");
  btn.disabled = true;
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("loginEmail").value,
        password: document.getElementById("loginPassword").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal masuk.");
    document.getElementById("loginPassword").value = "";
    enterWorkspace(data.user);
  } catch (err) {
    showAuthAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("registerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  const btn = document.getElementById("regSubmitBtn");
  btn.disabled = true;
  try {
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: document.getElementById("regName").value,
        email: document.getElementById("regEmail").value,
        password: document.getElementById("regPassword").value,
        invite_code: document.getElementById("regInvite").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mendaftar.");
    document.getElementById("regPassword").value = "";
    enterWorkspace(data.user);
    if (data.migrated_legacy) {
      showAlert("Akun pertama aktif. Data modul, profil, dan dokumen lama otomatis terhubung.");
    } else {
      showAlert(`Selamat datang, ${data.user.full_name}. Lengkapi Kop & Identitas sekolah sebelum mulai.`);
    }
  } catch (err) {
    showAuthAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

async function handleLogout() {
  await fetch("/api/auth/logout", { method: "POST" });
  showLanding();
}

async function handleLogoutAll() {
  if (!confirm("Keluar dari semua perangkat? Semua sesi login akun ini akan dihapus.")) return;
  await fetch("/api/auth/logout-all", { method: "POST" });
  showLanding();
}

// ================= NAVIGASI WORKSPACE =================
function switchTab(name) {
  document.querySelectorAll(".ws-section").forEach((s) => s.classList.remove("active"));
  document.querySelectorAll("[data-tab]").forEach((b) => b.classList.remove("active"));
  document.getElementById(`tab-${name}`).classList.add("active");
  const activeNav = document.querySelector(`[data-tab="${name}"]`);
  if (activeNav) activeNav.classList.add("active");

  document.getElementById("topbarTitle").textContent = TAB_TITLES[name] || "Guru AI";

  const offcanvasEl = document.getElementById("sidebarNav");
  const ocInstance = bootstrap.Offcanvas.getInstance(offcanvasEl);
  if (ocInstance) ocInstance.hide();

  if (name === "dashboard") loadDashboard();
  if (["modules", "paket", "rpp", "soal", "ppt", "semester"].includes(name)) loadModules();
  if (name === "semester") {
    loadCalendar();
    loadStudents();
    loadAttendanceSummary();
  }
  if (name === "history") loadDocuments();
  if (name === "profile") loadActivityLogs();
  if (["dashboard", "profile", "paket", "rpp", "soal", "ppt", "semester"].includes(name)) loadProfile();
}

function openProfileSettings(returnTab = null) {
  returnTabAfterProfileSave = returnTab;
  switchTab("profile");
}

// ================= DASHBOARD & STATUS PROVIDER =================
async function loadDashboard() {
  try {
    const res = await apiFetch("/api/dashboard/summary");
    if (res.ok) {
      const data = await res.json();
      renderDashboardData(data);
      return;
    }
  } catch (err) {
    if (err.message === "Sesi berakhir.") return;
  }

  const [modRes, docRes] = await Promise.all([apiFetch("/api/modules"), apiFetch("/api/documents")]);
  const { modules = [] } = await modRes.json();
  const { documents = [] } = await docRes.json();
  const countType = (t) => documents.filter((d) => d.doc_type === t).length;
  renderDashboardData({
    stats: {
      modules_count: modules.length,
      total_chars: modules.reduce((acc, m) => acc + (m.char_count || 0), 0),
      total_docs: documents.length,
      rpp_count: countType("rpp"),
      soal_count: countType("soal"),
      ppt_count: countType("ppt"),
      paket_count: countType("paket"),
    },
    recent_documents: documents.slice(0, 6),
    active_providers_count: null,
    providers: [],
  });
}

function renderDashboardData(data) {
  const s = data.stats;
  document.getElementById("kpiModules").textContent = s.modules_count;
  document.getElementById("kpiChars").textContent = `${(s.total_chars || 0).toLocaleString("id-ID")} karakter di cache`;
  document.getElementById("kpiTotalDocs").textContent = s.total_docs;
  let breakdown = `${s.rpp_count} RPP · ${s.soal_count} Soal · ${s.ppt_count} PPT`;
  if (s.perencanaan_count) breakdown += ` · ${s.perencanaan_count} Perencanaan`;
  if (s.rapor_count) breakdown += ` · ${s.rapor_count} Rapor`;
  document.getElementById("kpiBreakdown").textContent = breakdown;
  document.getElementById("kpiPaket").textContent = s.paket_count;
  document.getElementById("kpiProviders").textContent =
    data.active_providers_count !== null ? `${data.active_providers_count} / 4` : "Aktif";

  const tbody = document.getElementById("dashRecentBody");
  if (!data.recent_documents || !data.recent_documents.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="3" class="empty-cell">
          <div class="empty-state">
            <span class="empty-state-icon"><i class="bi bi-file-earmark-plus"></i></span>
            <div class="empty-state-title">Belum ada dokumen</div>
            <div class="empty-state-text">Unggah modul referensi dulu, lalu susun RPP, soal, dan presentasi.</div>
            <button type="button" class="btn btn-outline-primary btn-sm" onclick="switchTab('modules')">
              <i class="bi bi-cloud-arrow-up me-1"></i>Unggah Modul Pertama
            </button>
          </div>
        </td>
      </tr>
    `;
  } else {
    tbody.innerHTML = data.recent_documents.map((d) => {
      const dl = d.download_zip_url || d.download_url || d.download_pptx_url || "#";
      const extLabel = d.download_zip_url ? ".zip" : (d.download_url ? ".docx" : ".pptx");
      return `
        <tr>
          <td class="ps-3">${docTypeBadge(d.doc_type)}</td>
          <td>
            <div class="fw-semibold">${escapeHtml(d.title)}</div>
            <div class="text-secondary small">${escapeHtml(d.mata_pelajaran)} · ${escapeHtml(d.created_at)}</div>
          </td>
          <td class="text-end pe-3">
            <a class="btn btn-outline-secondary btn-sm" href="${dl}" download>Unduh ${extLabel}</a>
          </td>
        </tr>
      `;
    }).join("");
  }

  renderProvidersList(data.providers || []);
}

function renderProvidersList(providers, pingMap = {}) {
  const box = document.getElementById("dashProvidersList");
  if (!providers.length) {
    box.innerHTML = `<div class="text-secondary small">Router otomatis: Groq → OpenRouter → DeepSeek → Gemini.</div>`;
    return;
  }
  box.innerHTML = providers.map((p) => {
    const ping = pingMap[p.provider];
    let badge = p.configured
      ? `<span class="badge text-bg-success bg-opacity-75">Terkonfigurasi</span>`
      : `<span class="badge text-bg-secondary">Kosong</span>`;
    let detail = p.configured ? `${p.models.length} model (${p.key_preview})` : "Belum diisi di .env";

    if (ping) {
      if (ping.status === "ok") {
        badge = `<span class="badge text-bg-success">${ping.latency_ms} ms</span>`;
        detail = ping.message;
      } else if (ping.status === "error") {
        badge = `<span class="badge text-bg-danger">Gagal</span>`;
        detail = ping.message;
      }
    }
    return `
      <div class="list-group-item bg-transparent px-0 py-3 d-flex justify-content-between align-items-start gap-2">
        <div>
          <div class="fw-semibold small">${escapeHtml(p.provider)}</div>
          <div class="text-secondary" style="font-size:0.75rem;">${escapeHtml(p.role)}</div>
          <div class="text-secondary mono-text mt-1">${escapeHtml(detail)}</div>
        </div>
        <div>${badge}</div>
      </div>
    `;
  }).join("");
}

async function pingProviders() {
  const btn = document.getElementById("pingProvidersBtn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Menguji...`;
  try {
    const [sumRes, pingRes] = await Promise.all([
      apiFetch("/api/dashboard/summary"),
      apiFetch("/api/system/providers/ping", { method: "POST" }),
    ]);
    if (!pingRes.ok) throw new Error("Endpoint uji koneksi tidak tersedia.");
    const sumData = await sumRes.json();
    const pingData = await pingRes.json();
    const pingMap = {};
    (pingData.results || []).forEach((r) => { pingMap[r.provider] = r; });
    renderProvidersList(sumData.providers || [], pingMap);
    showAlert("Uji konektivitas provider AI selesai.");
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<i class="bi bi-activity me-1"></i>Uji Koneksi`;
  }
}

// ================= PROFIL & KOP SURAT =================
function updateProfileIndicators(p) {
  const kop = p.kop_surat || {};
  const isComplete = Boolean(p.nama_penyusun && p.satuan_pendidikan);

  document.getElementById("sidebarProfileName").textContent =
    isComplete ? p.nama_penyusun : (currentUser?.full_name || "Profil belum diatur");
  document.getElementById("sidebarProfileSchool").textContent =
    isComplete ? p.satuan_pendidikan : "Klik untuk atur kop sekolah";

  document.querySelectorAll(".js-profile-banner").forEach((banner) => {
    const schoolLine = banner.querySelector(".js-banner-school");
    const teacherLine = banner.querySelector(".js-banner-teacher");
    const btn = banner.querySelector(".js-banner-btn");

    if (!isComplete) {
      banner.classList.add("warning");
      schoolLine.textContent = "Profil Guru & Kop Surat belum dilengkapi";
      teacherLine.textContent = "Isi sekali agar kop sekolah, identitas, dan logo otomatis tertanam di semua dokumen.";
      btn.textContent = "Lengkapi Sekarang";
      btn.className = "btn btn-warning btn-sm js-banner-btn flex-shrink-0 fw-semibold";
    } else {
      banner.classList.remove("warning");
      const instansiPrefix = kop.instansi ? `${kop.instansi} — ` : "";
      schoolLine.textContent = `${instansiPrefix}${p.satuan_pendidikan}`;
      const logoInfo = (kop.logo_kiri || kop.logo_kanan) ? " · Logo terpasang" : "";
      teacherLine.textContent = `Penyusun: ${p.nama_penyusun} · TA ${p.tahun_pelajaran || "2026/2027"}${logoInfo}`;
      btn.textContent = "Ubah Kop & Identitas";
      btn.className = "btn btn-outline-secondary btn-sm js-banner-btn flex-shrink-0";
    }
  });
}

async function loadProfile() {
  const res = await apiFetch("/api/profile");
  const p = await res.json();
  const kop = p.kop_surat || {};

  document.getElementById("profInstansi").value = kop.instansi || "";
  document.getElementById("profSekolah").value = p.satuan_pendidikan || "";
  document.getElementById("profAlamat").value = kop.alamat || "";
  document.getElementById("profKontak").value = kop.kontak || "";
  document.getElementById("profPenyusun").value = p.nama_penyusun || "";
  document.getElementById("profNipPenyusun").value = p.nip_penyusun || "-";
  document.getElementById("profKepsek").value = p.nama_kepala_sekolah || "";
  document.getElementById("profNipKepsek").value = p.nip_kepala_sekolah || "-";
  document.getElementById("profKota").value = p.kota || "Bekasi";
  document.getElementById("profTahun").value = p.tahun_pelajaran || "2026/2027";
  document.getElementById("profGayaKop").value = kop.gaya_kop || "formal";
  document.getElementById("logoKiriStatus").textContent = kop.logo_kiri ? "Terpasang" : "Belum ada";
  document.getElementById("logoKananStatus").textContent = kop.logo_kanan ? "Terpasang" : "Belum ada";
  document.getElementById("profHapusLogoKiri").checked = false;
  document.getElementById("profHapusLogoKanan").checked = false;

  updateProfileIndicators(p);
}

document.getElementById("profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("instansi", document.getElementById("profInstansi").value);
  fd.append("satuan_pendidikan", document.getElementById("profSekolah").value);
  fd.append("alamat", document.getElementById("profAlamat").value);
  fd.append("kontak", document.getElementById("profKontak").value);
  fd.append("nama_penyusun", document.getElementById("profPenyusun").value);
  fd.append("nip_penyusun", document.getElementById("profNipPenyusun").value);
  fd.append("nama_kepala_sekolah", document.getElementById("profKepsek").value);
  fd.append("nip_kepala_sekolah", document.getElementById("profNipKepsek").value);
  fd.append("kota", document.getElementById("profKota").value);
  fd.append("tahun_pelajaran", document.getElementById("profTahun").value);
  fd.append("gaya_kop", document.getElementById("profGayaKop").value);

  const lk = document.getElementById("profLogoKiri").files[0];
  const lr = document.getElementById("profLogoKanan").files[0];
  if (lk) fd.append("logo_kiri", lk);
  if (lr) fd.append("logo_kanan", lr);
  if (document.getElementById("profHapusLogoKiri").checked && !lk) fd.append("hapus_logo_kiri", "true");
  if (document.getElementById("profHapusLogoKanan").checked && !lr) fd.append("hapus_logo_kanan", "true");

  const res = await apiFetch("/api/profile", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) return showAlert(data.detail || "Gagal menyimpan profil.", "error");

  updateProfileIndicators(data.profile);
  showAlert("Profil guru dan kop surat berhasil disimpan.");

  if (returnTabAfterProfileSave) {
    const target = returnTabAfterProfileSave;
    returnTabAfterProfileSave = null;
    switchTab(target);
  } else {
    loadProfile();
  }
});

const ACTIVITY_LABELS = {
  register: "Pendaftaran",
  login: "Masuk",
  login_failed: "Gagal masuk",
  logout: "Keluar",
  logout_all: "Keluar semua",
  profile_update: "Ubah profil",
  module_upload: "Unggah modul",
  module_delete: "Hapus modul",
  generate_rpp: "Generate RPP",
  generate_soal: "Generate soal",
  generate_ppt: "Generate PPT",
  generate_paket: "Generate paket",
  document_edit: "Sunting dokumen",
  document_delete: "Hapus dokumen",
  rpp_regenerate_section: "Generate ulang bagian",
  document_restore: "Pulihkan versi",
  document_share: "Bagikan dokumen",
  document_unshare: "Cabut berbagi",
  module_import_url: "Impor modul URL",
  password_forgot: "Lupa password",
  password_reset: "Reset password",
  calendar_save: "Simpan kalender",
  generate_perencanaan: "Generate ATP/Prota/Promes",
  attendance_save: "Simpan absensi",
  grades_save: "Simpan nilai",
  generate_rapor: "Generate rapor",
  generate_paket_semester: "Generate paket semester",
};

async function loadActivityLogs() {
  const tbody = document.getElementById("activityTableBody");
  if (!tbody) return;
  apiFetch("/api/usage")
    .then((r) => (r.ok ? r.json() : null))
    .then((u) => {
      const el = document.getElementById("usageSummary");
      if (!el || !u) return;
      const limit = u.daily_limit > 0 ? `${u.daily_limit} generate/hari` : "tanpa batas harian";
      const t = u.today || {};
      el.textContent = `Pemakaian hari ini: ${u.today_total} generate (RPP ${t.rpp || 0}, Soal ${t.soal || 0}, PPT ${t.ppt || 0}, Paket ${t.paket || 0}) · Batas akun: ${limit} · Total: ${u.total_all}`;
    })
    .catch(() => {});
  try {
    const res = await apiFetch("/api/audit-logs?limit=30");
    const data = await res.json();
    const logs = data.logs || [];
    if (!logs.length) {
      tbody.innerHTML = '<tr><td colspan="3" class="text-center text-secondary py-3">Belum ada aktivitas.</td></tr>';
      return;
    }
    tbody.innerHTML = logs.map((item) => `
      <tr>
        <td class="text-secondary small text-nowrap">${escapeHtml(item.created_at)}</td>
        <td><span class="badge text-bg-secondary">${escapeHtml(ACTIVITY_LABELS[item.action] || item.action)}</span></td>
        <td class="small">${escapeHtml(item.detail)}</td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="3" class="text-center text-danger py-3">Gagal memuat aktivitas.</td></tr>';
  }
}

// ================= MODUL & CACHE OCR =================
async function loadModules(selectId = null) {
  const res = await apiFetch("/api/modules");
  const { modules } = await res.json();
  const selects = document.querySelectorAll(".js-module-select");
  const tbody = document.getElementById("modulesTableBody");

  if (!modules.length) {
    selects.forEach((s) => {
      s.innerHTML = `<option value="">-- Belum ada modul, unggah di Pustaka Modul atau tab RPP --</option>`;
    });
    tbody.innerHTML = `
      <tr>
        <td colspan="5" class="empty-cell">
          <div class="empty-state">
            <span class="empty-state-icon"><i class="bi bi-folder2-open"></i></span>
            <div class="empty-state-title">Pustaka masih kosong</div>
            <div class="empty-state-text">Unggah file di formulir atas atau impor dari tautan.</div>
          </div>
        </td>
      </tr>
    `;
    return;
  }

  const optsHtml = modules.map((m) =>
    `<option value="${m.id}">${escapeHtml(m.filename)} (Hal: ${escapeHtml(m.page_range)} · ${m.char_count.toLocaleString("id-ID")} karakter)</option>`
  ).join("");

  selects.forEach((s) => {
    const prev = s.value;
    s.innerHTML = optsHtml;
    if (selectId) s.value = String(selectId);
    else if (prev && [...s.options].some((o) => o.value === prev)) s.value = prev;
  });

  tbody.innerHTML = modules.map((m) => `
    <tr>
      <td class="ps-3">
        <div class="fw-semibold">${escapeHtml(m.filename)}</div>
        <div class="text-secondary small">${escapeHtml(m.created_at)}</div>
      </td>
      <td class="d-none d-md-table-cell">${escapeHtml(m.page_range)}</td>
      <td class="d-none d-md-table-cell tabular-nums">${m.char_count.toLocaleString("id-ID")}</td>
      <td class="d-none d-lg-table-cell text-secondary small">${escapeHtml(m.preview)}...</td>
      <td class="text-end pe-3">
        <button class="btn btn-outline-danger btn-sm" onclick="deleteModule(${m.id})">Hapus</button>
      </td>
    </tr>
  `).join("");
}

async function handleModuleUpload(fileInputId, startId, endId, btnId) {
  const fileInput = document.getElementById(fileInputId);
  const file = fileInput.files[0];
  if (!file) return;

  const btn = document.getElementById(btnId);
  const origHtml = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Ekstrak...`;

  const fd = new FormData();
  fd.append("file", file);
  fd.append("start_page", document.getElementById(startId).value || "1");
  fd.append("end_page", document.getElementById(endId).value || "");
  fd.append("async_mode", "true");

  try {
    const res = await apiFetch("/api/modules/upload", { method: "POST", body: fd });
    let data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengunggah modul.");
    if (res.status === 202) {
      data = await waitForJob(data.job_id, (msg) => {
        btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>${escapeHtml(msg)}`;
      });
    }
    const note = data.cached ? "Dimuat instan dari cache OCR." : `Ekstraksi selesai dalam ${data.elapsed} detik.`;
    showAlert(`${data.module.filename}: ${note}`);
    await loadModules(data.module.id);
    fileInput.value = "";
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = origHtml;
  }
}

document.getElementById("quickUploadForm").addEventListener("submit", (e) => {
  e.preventDefault();
  handleModuleUpload("quickFile", "quickStart", "quickEnd", "quickUploadBtn");
});

document.getElementById("libraryUploadForm").addEventListener("submit", (e) => {
  e.preventDefault();
  handleModuleUpload("libFile", "libStart", "libEnd", "libUploadBtn");
});

document.getElementById("importUrlForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("importUrlInput");
  const btn = document.getElementById("importUrlBtn");
  const url = input.value.trim();
  if (!url) return;
  btn.disabled = true;
  btn.textContent = "Mengambil...";
  try {
    const res = await apiFetch("/api/modules/import-url", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengimpor modul dari URL.");
    showAlert(`${data.module.filename}: ${data.cached ? "dimuat dari cache" : `berhasil diimpor (${data.elapsed} detik)`}.`);
    input.value = "";
    await loadModules(data.module.id);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Ambil & Simpan Modul";
  }
});

async function forgotPassword() {
  const email = document.getElementById("loginEmail").value.trim() || prompt("Masukkan email akun Anda:");
  if (!email) return;
  try {
    const res = await fetch("/api/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal meminta reset password.");
    showAuthAlert(data.message || "Jika email terdaftar, tautan reset password akan dikirim.", "ok");
    if (data.reset_link) {
      showAlert(`Mode pengembangan — tautan reset: ${data.reset_link}`);
    }
  } catch (err) {
    showAuthAlert(err.message, "error");
  }
}

async function handleResetTokenFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("reset_token");
  if (!token) return;
  const newPassword = prompt("Masukkan password baru (minimal 6 karakter):");
  if (newPassword === null) return;
  try {
    const res = await fetch("/api/auth/reset-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, new_password: newPassword }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengubah password.");
    params.delete("reset_token");
    const qs = params.toString();
    window.history.replaceState({}, "", window.location.pathname + (qs ? `?${qs}` : ""));
    openAuthModal("login", data.message || "Password berhasil diubah. Silakan masuk.");
  } catch (err) {
    showAlert(err.message, "error");
  }
}

window.addEventListener("offline", () => showAlert("Anda sedang luring. Data terakhir dari cache masih bisa dibuka.", "error"));
window.addEventListener("online", () => showAlert("Koneksi kembali tersambung."));

// ================= SATU SEMESTER: KALENDER, PERENCANAAN, SISWA, ABSENSI, NILAI, RAPOR =================
const semesterState = { students: [], grades: [] };

function scrollToSemStep(id) {
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function loadCalendar() {
  const tahunEl = document.getElementById("calTahun");
  if (!tahunEl) return;
  try {
    const params = new URLSearchParams({ semester: document.getElementById("calSemester").value });
    if (tahunEl.value.trim()) params.set("tahun_pelajaran", tahunEl.value.trim());
    const res = await apiFetch(`/api/semester/calendar?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) return;
    if (data.calendar) {
      tahunEl.value = data.calendar.tahun_pelajaran;
      document.getElementById("calStart").value = data.calendar.start_date;
      document.getElementById("calEnd").value = data.calendar.end_date;
      document.getElementById("calHolidays").value = (data.calendar.holidays || [])
        .map((h) => `${h.tanggal}, ${h.keterangan}`).join("\n");
    }
    renderCalendarWeeks(data.weeks || [], data.summary);
  } catch (err) {
    if (err.message !== "Sesi berakhir.") console.warn(err);
  }
}

function renderCalendarWeeks(weeks, summary) {
  const tbody = document.getElementById("calendarWeeksBody");
  const sum = document.getElementById("calendarSummary");
  if (!weeks.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="5" class="empty-cell">
          <div class="empty-state empty-state-compact">
            <span class="empty-state-icon"><i class="bi bi-calendar3"></i></span>
            <div class="empty-state-title">Belum ada kalender tersimpan</div>
            <div class="empty-state-text">Isi tanggal mulai, tanggal selesai, lalu simpan untuk menghitung minggu efektif.</div>
          </div>
        </td>
      </tr>
    `;
    if (sum) sum.textContent = "";
    return;
  }
  if (sum && summary) {
    sum.textContent = `${summary.jumlah_minggu} minggu · ${summary.minggu_efektif} minggu efektif · ${summary.total_hari_efektif} hari efektif`;
  }
  tbody.innerHTML = weeks.map((w) => `
    <tr class="${w.efektif ? "" : "table-secondary"}">
      <td>${w.minggu_ke}</td>
      <td>${escapeHtml(w.mulai)}</td>
      <td>${escapeHtml(w.selesai)}</td>
      <td>${w.hari_efektif}</td>
      <td class="small text-secondary">${escapeHtml((w.libur || []).map((h) => `${h.keterangan} (${h.tanggal})`).join(", ")) || "-"}</td>
    </tr>
  `).join("");
}

document.getElementById("calendarForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("saveCalendarBtn");
  const holidays = document.getElementById("calHolidays").value
    .split("\n").map((line) => line.trim()).filter(Boolean)
    .map((line) => {
      const parts = line.split(/[,;|]/);
      return { tanggal: parts[0].trim(), keterangan: parts.slice(1).join(",").trim() || "Libur" };
    });
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/semester/calendar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tahun_pelajaran: document.getElementById("calTahun").value.trim(),
        semester: Number(document.getElementById("calSemester").value),
        start_date: document.getElementById("calStart").value,
        end_date: document.getElementById("calEnd").value,
        holidays,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyimpan kalender.");
    document.getElementById("calTahun").value = data.calendar.tahun_pelajaran;
    renderCalendarWeeks(data.weeks || [], data.summary);
    showAlert("Kalender pendidikan tersimpan.");
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("planningForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("generatePlanningBtn");
  const status = document.getElementById("planningStatus");
  btn.disabled = true;
  status.textContent = "Menyusun ATP, Prota, dan Promes...";
  try {
    const moduleVal = document.getElementById("planModuleSelect").value;
    const res = await apiFetch("/api/semester/planning", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: moduleVal ? Number(moduleVal) : null,
        mata_pelajaran: document.getElementById("planMapel").value,
        fase_kelas: document.getElementById("planFase").value,
        semester: Number(document.getElementById("planSemester").value),
        tahun_pelajaran: document.getElementById("planTahun").value,
        topik: document.getElementById("planTopik").value,
        cp: document.getElementById("planCp").value,
        jp_per_topik: Number(document.getElementById("planJp").value || 4),
        nama_dokumen: document.getElementById("planOutName").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyusun perencanaan.");
    revealResult("planningResultCard");
    document.getElementById("planningResultMeta").textContent =
      `${data.mata_pelajaran} · Semester ${data.semester} · ${data.topik.length} topik · Selesai dalam ${data.elapsed} detik`;
    document.getElementById("planAtpDocx").href = data.documents.atp.download_url;
    document.getElementById("planAtpXlsx").href = data.documents.atp.download_xlsx_url;
    document.getElementById("planProtaDocx").href = data.documents.prota.download_url;
    document.getElementById("planProtaXlsx").href = data.documents.prota.download_xlsx_url;
    document.getElementById("planPromesDocx").href = data.documents.promes.download_url;
    document.getElementById("planPromesXlsx").href = data.documents.promes.download_xlsx_url;
    showAlert("ATP, Prota, dan Promes berhasil disusun.");
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

document.getElementById("semesterPaketForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const moduleId = document.getElementById("semPaketModule").value;
  if (!moduleId) return showAlert("Pilih modul referensi terlebih dahulu.", "error");
  const btn = document.getElementById("semesterPaketBtn");
  const status = document.getElementById("semesterPaketStatus");
  btn.disabled = true;
  status.textContent = "Menyusun paket satu semester...";
  try {
    const res = await apiFetch("/api/jobs/semester-paket", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: Number(moduleId),
        mata_pelajaran: document.getElementById("semPaketMapel").value,
        fase_kelas: document.getElementById("semPaketFase").value,
        semester: Number(document.getElementById("semPaketSemester").value),
        tahun_pelajaran: document.getElementById("planTahun").value,
        topik: document.getElementById("semPaketTopik").value,
        cp: document.getElementById("semPaketCp").value,
        jumlah_pg: Number(document.getElementById("semPaketPg").value || 0),
        jumlah_uraian: Number(document.getElementById("semPaketUraian").value || 0),
        jumlah_slide: Number(document.getElementById("semPaketSlide").value || 8),
        tema_warna: document.getElementById("semPaketTema").value,
      }),
    });
    const jobRes = await res.json();
    if (!res.ok) throw new Error(jobRes.detail || "Gagal menyusun Paket Satu Semester.");
    const data = await waitForJob(jobRes.job_id, (msg) => { status.textContent = msg; });
    revealResult("semesterPaketResultCard");
    document.getElementById("semesterPaketMeta").textContent =
      `${data.mata_pelajaran} · Semester ${data.semester} · Selesai dalam ${data.elapsed} detik · ${data.zip_filename}`;
    document.getElementById("semesterPaketZip").href = data.download_zip_url;
    showAlert("Paket satu semester berhasil dibuat.");
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

async function loadStudents() {
  const tbody = document.getElementById("studentsTableBody");
  if (!tbody) return;
  try {
    const res = await apiFetch("/api/students");
    const data = await res.json();
    if (!res.ok) return;
    semesterState.students = data.students || [];
    renderStudentsTable();
  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="5" class="text-center text-danger small py-3">Gagal memuat siswa.</td></tr>';
  }
}

function renderStudentsTable() {
  const tbody = document.getElementById("studentsTableBody");
  if (!semesterState.students.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="text-center text-secondary small py-3">Belum ada siswa. Impor atau tambah siswa di atas.</td></tr>';
    return;
  }
  tbody.innerHTML = semesterState.students.map((s) => `
    <tr>
      <td>${escapeHtml(s.nis) || "-"}</td>
      <td>${escapeHtml(s.nama)}</td>
      <td>${escapeHtml(s.kelas) || "-"}</td>
      <td>${escapeHtml(s.jenis_kelamin) || "-"}</td>
      <td class="text-end pe-2"><button class="btn btn-outline-danger btn-sm" onclick="deleteStudent(${s.id})">Hapus</button></td>
    </tr>
  `).join("");
}

async function importStudents() {
  const text = document.getElementById("studentImportText").value;
  if (!text.trim()) return showAlert("Tempel data siswa terlebih dahulu.", "error");
  const btn = document.getElementById("importStudentsBtn");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/students/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengimpor siswa.");
    document.getElementById("studentImportText").value = "";
    semesterState.students = data.students || [];
    renderStudentsTable();
    showAlert(`${data.added} siswa ditambahkan, ${data.skipped} dilewati (duplikat).`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function importStudentsFile() {
  const input = document.getElementById("studentImportFile");
  const file = input.files && input.files[0];
  if (!file) return showAlert("Pilih file .xlsx, .csv, atau .txt terlebih dahulu.", "error");
  const btn = document.getElementById("importStudentsFileBtn");
  btn.disabled = true;
  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await apiFetch("/api/students/import-file", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengimpor file siswa.");
    input.value = "";
    semesterState.students = data.students || [];
    renderStudentsTable();
    showAlert(`${data.added} siswa ditambahkan, ${data.skipped} dilewati (duplikat).`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function addStudent() {
  const nama = document.getElementById("studentNama").value.trim();
  if (!nama) return showAlert("Nama siswa wajib diisi.", "error");
  try {
    const res = await apiFetch("/api/students", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nis: document.getElementById("studentNis").value,
        nama,
        kelas: document.getElementById("studentKelas").value,
        jenis_kelamin: document.getElementById("studentJk").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menambah siswa.");
    document.getElementById("studentNis").value = "";
    document.getElementById("studentNama").value = "";
    await loadStudents();
    showAlert("Siswa ditambahkan.");
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function deleteStudent(id) {
  if (!confirm("Hapus siswa ini? Absensi dan nilainya ikut terhapus.")) return;
  await apiFetch(`/api/students/${id}`, { method: "DELETE" });
  await loadStudents();
}

async function loadAttendanceForDate() {
  const tanggal = document.getElementById("attendanceDate").value;
  if (!tanggal) return showAlert("Pilih tanggal absensi terlebih dahulu.", "error");
  if (!semesterState.students.length) await loadStudents();
  const tbody = document.getElementById("attendanceTableBody");
  try {
    const res = await apiFetch(`/api/attendance?tanggal=${encodeURIComponent(tanggal)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal memuat absensi.");
    const map = {};
    (data.attendance || []).forEach((a) => { map[a.student_id] = a; });
    if (!semesterState.students.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="text-center text-secondary small py-3">Belum ada siswa.</td></tr>';
      return;
    }
    tbody.innerHTML = semesterState.students.map((s) => {
      const cur = map[s.id] || {};
      const status = cur.status || "hadir";
      const opts = ["hadir", "sakit", "izin", "alfa"].map((v) =>
        `<option value="${v}"${status === v ? " selected" : ""}>${v.charAt(0).toUpperCase() + v.slice(1)}</option>`
      ).join("");
      return `
        <tr>
          <td>${escapeHtml(s.nama)}<div class="text-secondary small">${escapeHtml(s.nis)}</div></td>
          <td>${escapeHtml(s.kelas)}</td>
          <td><select class="form-select form-select-sm" id="att-${s.id}">${opts}</select></td>
          <td><input type="text" class="form-control form-control-sm" id="att-note-${s.id}" value="${escapeHtml(cur.keterangan || "")}" /></td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function saveAttendance() {
  const tanggal = document.getElementById("attendanceDate").value;
  if (!tanggal) return showAlert("Pilih tanggal absensi terlebih dahulu.", "error");
  if (!semesterState.students.length) return showAlert("Belum ada siswa.", "error");
  const records = semesterState.students.map((s) => ({
    student_id: s.id,
    status: document.getElementById(`att-${s.id}`) ? document.getElementById(`att-${s.id}`).value : "hadir",
    keterangan: document.getElementById(`att-note-${s.id}`) ? document.getElementById(`att-note-${s.id}`).value : "",
  }));
  const btn = document.getElementById("saveAttendanceBtn");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/attendance/bulk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tanggal, records }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyimpan absensi.");
    showAlert(`Absensi tanggal ${data.tanggal} tersimpan untuk ${data.saved} siswa.`);
    loadAttendanceSummary();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function loadAttendanceSummary() {
  const tbody = document.getElementById("attendanceSummaryBody");
  if (!tbody) return;
  try {
    const res = await apiFetch("/api/attendance/summary");
    const data = await res.json();
    if (!res.ok) return;
    const rows = data.summary || [];
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="text-center text-secondary small py-3">Belum ada siswa.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((r) => `
      <tr>
        <td>${escapeHtml(r.nama)}</td>
        <td>${r.hadir}</td><td>${r.sakit}</td><td>${r.izin}</td><td>${r.alfa}</td><td>${r.total}</td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="6" class="text-center text-danger small py-3">Gagal memuat rekap absensi.</td></tr>';
  }
}

async function loadGradeGrid() {
  const mapel = document.getElementById("gradeMapel").value.trim();
  const jenis = document.getElementById("gradeJenis").value;
  if (!mapel) return showAlert("Isi mata pelajaran terlebih dahulu.", "error");
  if (!semesterState.students.length) await loadStudents();
  const tbody = document.getElementById("gradeTableBody");
  try {
    const res = await apiFetch(`/api/grades?mata_pelajaran=${encodeURIComponent(mapel)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal memuat nilai.");
    const valMap = {};
    (data.grades || []).forEach((g) => { if (g.jenis === jenis) valMap[g.student_id] = g.nilai; });
    if (!semesterState.students.length) {
      tbody.innerHTML = '<tr><td colspan="3" class="text-center text-secondary small py-3">Belum ada siswa.</td></tr>';
      return;
    }
    tbody.innerHTML = semesterState.students.map((s) => `
      <tr>
        <td>${escapeHtml(s.nama)}<div class="text-secondary small">${escapeHtml(s.nis)}</div></td>
        <td>${escapeHtml(s.kelas)}</td>
        <td><input type="number" class="form-control form-control-sm" id="grade-${s.id}" min="0" max="100" step="0.01" value="${valMap[s.id] !== undefined ? valMap[s.id] : ""}" /></td>
      </tr>
    `).join("");
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function saveGrades() {
  const mapel = document.getElementById("gradeMapel").value.trim();
  if (!mapel) return showAlert("Isi mata pelajaran terlebih dahulu.", "error");
  const records = [];
  semesterState.students.forEach((s) => {
    const el = document.getElementById(`grade-${s.id}`);
    if (el && el.value !== "") records.push({ student_id: s.id, nilai: Number(el.value) });
  });
  if (!records.length) return showAlert("Isi minimal satu nilai siswa.", "error");
  const btn = document.getElementById("saveGradesBtn");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/grades/bulk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mata_pelajaran: mapel,
        jenis: document.getElementById("gradeJenis").value,
        kktp: Number(document.getElementById("gradeKktp").value || 75),
        records,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyimpan nilai.");
    showAlert(`${data.saved} nilai berhasil disimpan.`);
    loadGradeAnalysis();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function loadGradeAnalysis() {
  const box = document.getElementById("gradeAnalysisBox");
  const mapel = document.getElementById("gradeMapel").value.trim();
  const kktp = Number(document.getElementById("gradeKktp").value || 75);
  box.innerHTML = '<span class="text-secondary">Menganalisis nilai...</span>';
  try {
    const params = new URLSearchParams({ kktp: String(kktp) });
    if (mapel) params.set("mata_pelajaran", mapel);
    const res = await apiFetch(`/api/grades/analysis?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menganalisis nilai.");
    if (!data.students || !data.students.length) {
      box.innerHTML = '<div class="text-secondary">Belum ada siswa atau nilai untuk dianalisis.</div>';
      return;
    }
    const mapelHtml = (data.mapel || []).map((m) => `
      <tr><td>${escapeHtml(m.mata_pelajaran)}</td><td>${m.rata_rata}</td><td>${m.nilai_tertinggi}</td><td>${m.nilai_terendah}</td><td>${m.tuntas}</td><td>${m.remedial}</td></tr>
    `).join("");
    const siswaHtml = data.students.map((s) => `
      <tr>
        <td>${escapeHtml(s.nama)}</td>
        <td>${s.rata_rata}</td>
        <td>${escapeHtml(s.predikat)}</td>
        <td>${(s.mapel || []).map((m) => `${escapeHtml(m.mata_pelajaran)}: ${m.rata_rata} (${m.tuntas ? "Tuntas" : "Remedial"})`).join("; ") || "-"}</td>
      </tr>
    `).join("");
    box.innerHTML = `
      <div class="alert alert-secondary py-2 mb-2">Rata-rata kelas: <b>${data.kelas_rata_rata}</b> (predikat ${escapeHtml(data.predikat_kelas)}) · Tuntas: ${data.tuntas_count} siswa · Remedial: ${data.remedial_count} siswa · KKTP: ${data.kktp}</div>
      <div class="table-responsive mb-2"><table class="table table-sm align-middle mb-0"><thead><tr><th>Mapel</th><th>Rata-rata</th><th>Tertinggi</th><th>Terendah</th><th>Tuntas</th><th>Remedial</th></tr></thead><tbody>${mapelHtml}</tbody></table></div>
      <div class="table-responsive"><table class="table table-sm align-middle mb-0"><thead><tr><th>Nama</th><th>Rata-rata</th><th>Predikat</th><th>Rincian Mapel</th></tr></thead><tbody>${siswaHtml}</tbody></table></div>
    `;
  } catch (err) {
    box.innerHTML = `<div class="text-danger">${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById("raporForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("generateRaporBtn");
  const status = document.getElementById("raporStatus");
  btn.disabled = true;
  status.textContent = "Menyusun rapor...";
  try {
    const res = await apiFetch("/api/rapor/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        kelas: document.getElementById("raporKelas").value,
        semester: Number(document.getElementById("raporSemester").value),
        tahun_pelajaran: document.getElementById("raporTahun").value,
        kktp: Number(document.getElementById("raporKktp").value || 75),
        catatan: document.getElementById("raporCatatan").value,
        wali_kelas: document.getElementById("raporWali").value,
        mata_pelajaran: document.getElementById("raporMapel").value,
        nama_dokumen: document.getElementById("raporNama").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyusun rapor.");
    revealResult("raporResultCard");
    document.getElementById("raporResultMeta").textContent =
      `${data.jumlah_siswa} siswa · Wali kelas: ${data.wali_kelas || "-"} · Selesai dalam ${data.elapsed} detik · ${data.zip_filename}`;
    document.getElementById("raporZip").href = data.download_zip_url;
    document.getElementById("raporXlsx").href = data.download_xlsx_url;
    showAlert("Rapor berhasil disusun.");
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

async function deleteModule(id) {
  if (!confirm("Hapus modul ini dari pustaka cache?")) return;
  await apiFetch(`/api/modules/${id}`, { method: "DELETE" });
  loadModules();
}

// ================= GENERATE PAKET AJAR 1-KLIK (.ZIP) =================
document.getElementById("generatePaketForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const moduleId = document.getElementById("paketModuleSelect").value;
  if (!moduleId) return showAlert("Pilih modul referensi terlebih dahulu.", "error");

  const btn = document.getElementById("generatePaketBtn");
  const status = document.getElementById("paketGenStatus");
  btn.disabled = true;
  status.textContent = "Menyusun RPP, Bank Soal, dan PPT berurutan (mohon tunggu 20–45 detik)...";

  try {
    const res = await apiFetch("/api/jobs/paket", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: Number(moduleId),
        mata_pelajaran: document.getElementById("paketMapel").value,
        topik_materi: document.getElementById("paketTopik").value,
        fase_kelas: document.getElementById("paketFase").value,
        nama_paket: document.getElementById("paketNama").value,
        alokasi_waktu_rpp: document.getElementById("paketAlokasiRpp").value,
        model_pembelajaran: document.getElementById("paketModel").value,
        jumlah_pg: Number(document.getElementById("paketPg").value || 0),
        jumlah_opsi: Number(document.getElementById("paketOpsi").value || 4),
        jumlah_uraian: Number(document.getElementById("paketUraian").value || 0),
        jumlah_slide: Number(document.getElementById("paketSlide").value || 8),
        tema_warna: document.getElementById("paketTema").value,
      }),
    });
    const jobRes = await res.json();
    if (!res.ok) throw new Error(jobRes.detail || "Gagal menyusun Paket Ajar.");
    const data = await waitForJob(jobRes.job_id, (msg) => { status.textContent = msg; });

    revealResult("paketResultCard");
    document.getElementById("paketResultMeta").textContent =
      `${data.mata_pelajaran} — ${data.topik_materi} · Selesai dalam ${data.elapsed} detik · Arsip: ${data.zip_filename}`;
    document.getElementById("paketDownloadZip").href = data.download_zip_url;
    document.getElementById("paketLinkRpp").href = data.items.rpp.download_docx;
    document.getElementById("paketLinkSoalDocx").href = data.items.soal.download_docx;
    document.getElementById("paketLinkSoalXlsx").href = data.items.soal.download_xlsx;
    document.getElementById("paketLinkPptx").href = data.items.ppt.download_pptx;
    document.getElementById("paketLinkPdf").href = data.items.ppt.download_pdf;
    showAlert(`Paket lengkap '${data.topik_materi}' berhasil dikemas menjadi ${data.zip_filename}.`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

// ================= GENERATE RPP / SOAL / PPT SATUAN =================
document.getElementById("generateRppForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const moduleId = document.getElementById("rppModuleSelect").value;
  if (!moduleId) return showAlert("Unggah atau pilih modul referensi terlebih dahulu.", "error");

  const btn = document.getElementById("generateBtn");
  const status = document.getElementById("genStatus");
  btn.disabled = true;
  status.textContent = "Menyusun RPP via Multi-Provider AI Router...";

  try {
    const res = await apiFetch("/api/jobs/rpp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: Number(moduleId),
        mata_pelajaran: document.getElementById("rppMapel").value,
        topik_materi: document.getElementById("rppTopik").value,
        fase_kelas: document.getElementById("rppFase").value,
        alokasi_waktu: document.getElementById("rppAlokasi").value,
        model_pembelajaran: document.getElementById("rppModel").value,
        nama_dokumen: document.getElementById("rppOutName").value,
      }),
    });
    const jobRes = await res.json();
    if (!res.ok) throw new Error(jobRes.detail || "Gagal membuat RPP.");
    const data = await waitForJob(jobRes.job_id, (msg) => { status.textContent = msg; });

    revealResult("rppResultCard");
    document.getElementById("rppResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${data.docx_filename}` +
      (data.pdf_filename ? ` & ${data.pdf_filename}` : "");
    document.getElementById("rppDownloadLink").href = data.download_url;
    const rppPdfLink = document.getElementById("rppDownloadPdfLink");
    if (data.download_pdf_url) {
      rppPdfLink.href = data.download_pdf_url;
      rppPdfLink.classList.remove("d-none");
    } else {
      rppPdfLink.classList.add("d-none");
    }
    document.getElementById("rppOpenEditorBtn").onclick = () => {
      openDocumentEditor(data.document_id);
    };
    showAlert(`RPP '${data.data.identitas.topik_materi}' berhasil dibuat.`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

document.getElementById("generateSoalForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const moduleId = document.getElementById("soalModuleSelect").value;
  if (!moduleId) return showAlert("Pilih modul referensi terlebih dahulu.", "error");

  const btn = document.getElementById("generateSoalBtn");
  const status = document.getElementById("soalGenStatus");
  btn.disabled = true;
  status.textContent = "Menyusun soal, kisi-kisi, kunci & pembahasan...";

  try {
    const res = await apiFetch("/api/jobs/soal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: Number(moduleId),
        jenis_asesmen: document.getElementById("soalJenis").value,
        mata_pelajaran: document.getElementById("soalMapel").value,
        topik_materi: document.getElementById("soalTopik").value,
        fase_kelas: document.getElementById("soalFase").value,
        alokasi_waktu: document.getElementById("soalAlokasi").value,
        jumlah_pg: Number(document.getElementById("soalJumlahPg").value || 0),
        jumlah_opsi: Number(document.getElementById("soalJumlahOpsi").value || 4),
        jumlah_uraian: Number(document.getElementById("soalJumlahUraian").value || 0),
        tingkat_kesulitan: document.getElementById("soalKesulitan").value,
        referensi_soal_lama: document.getElementById("soalRefLama").value,
        nama_dokumen: document.getElementById("soalOutName").value,
      }),
    });
    const jobRes = await res.json();
    if (!res.ok) throw new Error(jobRes.detail || "Gagal membuat Bank Soal.");
    const data = await waitForJob(jobRes.job_id, (msg) => { status.textContent = msg; });

    const pgCount = (data.data.pilihan_ganda || []).length;
    const urCount = (data.data.uraian || []).length;
    revealResult("soalResultCard");
    document.getElementById("soalResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${pgCount} PG & ${urCount} Uraian · ${data.docx_filename}`;
    document.getElementById("soalDownloadDocx").href = data.download_url;
    document.getElementById("soalDownloadXlsx").href = data.download_xlsx_url;
    document.getElementById("soalOpenEditorBtn").onclick = () => {
      openDocumentEditor(data.document_id);
    };
    showAlert(`Bank Soal '${data.data.identitas.topik_materi}' berhasil dibuat.`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

document.getElementById("generatePptForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const moduleId = document.getElementById("pptModuleSelect").value;
  if (!moduleId) return showAlert("Pilih modul referensi terlebih dahulu.", "error");

  const btn = document.getElementById("generatePptBtn");
  const status = document.getElementById("pptGenStatus");
  btn.disabled = true;
  status.textContent = "Merancang slide presentasi (.pptx & .pdf) beserta speaker notes...";

  try {
    const res = await apiFetch("/api/jobs/ppt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        module_id: Number(moduleId),
        mata_pelajaran: document.getElementById("pptMapel").value,
        topik_materi: document.getElementById("pptTopik").value,
        fase_kelas: document.getElementById("pptFase").value,
        jumlah_slide: Number(document.getElementById("pptJumlahSlide").value || 8),
        tema_warna: document.getElementById("pptTema").value,
        gaya_penyampaian: document.getElementById("pptGaya").value,
        nama_dokumen: document.getElementById("pptOutName").value,
      }),
    });
    const jobRes = await res.json();
    if (!res.ok) throw new Error(jobRes.detail || "Gagal membuat PPT.");
    const data = await waitForJob(jobRes.job_id, (msg) => { status.textContent = msg; });

    revealResult("pptResultCard");
    document.getElementById("pptResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${data.total_slides} slide · ${data.pptx_filename}`;
    document.getElementById("pptDownloadLink").href = data.download_pptx_url;
    document.getElementById("pptDownloadPdfLink").href = data.download_pdf_url;
    document.getElementById("pptOpenEditorBtn").onclick = () => {
      openDocumentEditor(data.document_id);
    };
    showAlert(`Presentasi '${data.data.judul_presentasi}' berhasil dibuat.`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
    status.textContent = "";
  }
});

// ================= RIWAYAT, FILTER & EDITOR =================
function setHistoryFilter(filterType, btn) {
  activeHistoryFilter = filterType;
  document.querySelectorAll("#historyFilterPills button").forEach((b) => {
    b.classList.remove("btn-primary");
    b.classList.add("btn-outline-secondary");
  });
  if (btn) {
    btn.classList.remove("btn-outline-secondary");
    btn.classList.add("btn-primary");
  }
  renderDocumentsTable();
}

function resetHistoryFilter() {
  document.getElementById("historySearchInput").value = "";
  const allBtn = document.querySelector('#historyFilterPills [data-filter="all"]');
  setHistoryFilter("all", allBtn);
}

async function loadDocuments() {
  const res = await apiFetch("/api/documents");
  const { documents } = await res.json();
  allDocumentsCache = documents || [];
  renderDocumentsTable();
}

function renderDocumentsTable() {
  const tbody = document.getElementById("docsTableBody");
  const q = (document.getElementById("historySearchInput").value || "").trim().toLowerCase();

  const filtered = allDocumentsCache.filter((d) => {
    if (activeHistoryFilter === "perencanaan") {
      if (!["atp", "prota", "promes"].includes(d.doc_type)) return false;
    } else if (activeHistoryFilter !== "all" && d.doc_type !== activeHistoryFilter) {
      return false;
    }
    if (!q) return true;
    const hay = `${d.title} ${d.mata_pelajaran} ${d.fase_kelas} ${d.display_filename}`.toLowerCase();
    return hay.includes(q);
  });

  if (!filtered.length) {
    const noDocs = !allDocumentsCache.length && activeHistoryFilter === "all" && !q;
    tbody.innerHTML = noDocs
      ? `
      <tr>
        <td colspan="5" class="empty-cell">
          <div class="empty-state">
            <span class="empty-state-icon"><i class="bi bi-clock-history"></i></span>
            <div class="empty-state-title">Belum ada arsip dokumen</div>
            <div class="empty-state-text">Dokumen yang Anda buat akan muncul di sini dan bisa disunting ulang.</div>
            <button type="button" class="btn btn-outline-primary btn-sm" onclick="switchTab('paket')">
              <i class="bi bi-box-seam me-1"></i>Buat Paket Ajar
            </button>
          </div>
        </td>
      </tr>
    `
      : `
      <tr>
        <td colspan="5" class="empty-cell">
          <div class="empty-state empty-state-compact">
            <span class="empty-state-icon"><i class="bi bi-search"></i></span>
            <div class="empty-state-title">Tidak ada dokumen yang cocok</div>
            <div class="empty-state-text">Ubah kata kunci atau tampilkan semua jenis dokumen.</div>
            <button type="button" class="btn btn-outline-secondary btn-sm" onclick="resetHistoryFilter()">
              <i class="bi bi-x-circle me-1"></i>Reset Filter
            </button>
          </div>
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = filtered.map((d) => {
    const editBtn = ["rpp", "soal", "ppt"].includes(d.doc_type)
      ? `<button class="btn btn-outline-secondary btn-sm" onclick="openDocumentEditor(${d.id})">Edit</button>`
      : "";
    const docxBtn = d.download_url ? `<a class="btn btn-success btn-sm" href="${d.download_url}" download>.docx</a>` : "";
    const xlsxBtn = d.download_xlsx_url ? `<a class="btn btn-outline-secondary btn-sm" href="${d.download_xlsx_url}" download>.xlsx</a>` : "";
    const pptxBtn = d.download_pptx_url ? `<a class="btn btn-success btn-sm" href="${d.download_pptx_url}" download>.pptx</a>` : "";
    const pdfBtn = d.download_pdf_url ? `<a class="btn btn-outline-secondary btn-sm" href="${d.download_pdf_url}" download>.pdf</a>` : "";
    const zipBtn = d.download_zip_url ? `<a class="btn btn-success btn-sm" href="${d.download_zip_url}" download>.zip</a>` : "";

    return `
      <tr>
        <td class="ps-3">
          ${docTypeBadge(d.doc_type)}
          <div class="text-secondary small mt-1">${escapeHtml(d.created_at)}</div>
        </td>
        <td>
          <div class="fw-semibold">${escapeHtml(d.title)}</div>
          <div class="text-secondary mono-text">${escapeHtml(d.display_filename)}</div>
        </td>
        <td>
          <div>${escapeHtml(d.mata_pelajaran)}</div>
          <div class="text-secondary small">${escapeHtml(d.fase_kelas)}</div>
        </td>
        <td class="d-none d-md-table-cell"><span class="badge text-bg-secondary bg-opacity-50 text-body">${escapeHtml(d.provider_used)}</span></td>
        <td class="text-end pe-3">
          <div class="d-inline-flex flex-wrap gap-1 justify-content-end">
            ${editBtn}${docxBtn}${xlsxBtn}${pptxBtn}${pdfBtn}${zipBtn}
            <button class="btn btn-outline-primary btn-sm" onclick="shareDocument(${d.id})" title="Buat tautan berbagi publik (7 hari)">Bagikan</button>
            <button class="btn btn-outline-danger btn-sm" onclick="deleteDocument(${d.id})">Hapus</button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

async function openDocumentEditor(id) {
  const res = await apiFetch(`/api/documents/${id}`);
  const detail = await res.json();
  if (!res.ok) return showAlert(detail.detail || "Gagal memuat dokumen.", "error");

  currentEditingId = id;
  currentEditingData = detail.data;
  currentEditorDetail = detail;

  document.getElementById("editorRppCard").classList.add("d-none");
  document.getElementById("editorSoalCard").classList.add("d-none");
  document.getElementById("editorPptCard").classList.add("d-none");
  document.getElementById("editorVersionsCard").classList.add("d-none");

  if (detail.doc_type === "soal") openSoalEditor(detail);
  else if (detail.doc_type === "ppt") openPptEditor(detail);
  else if (detail.doc_type === "rpp") openRppEditor(detail);
  if (detail.doc_type !== "paket") loadDocumentVersions(id);
  const drawerEl = document.getElementById("editorDrawer");
  if (drawerEl) bootstrap.Offcanvas.getOrCreateInstance(drawerEl).show();
}

async function loadDocumentVersions(docId) {
  const body = document.getElementById("editorVersionsBody");
  if (!body) return;
  try {
    const res = await apiFetch(`/api/documents/${docId}/versions`);
    const data = await res.json();
    const versions = data.versions || [];
    const card = document.getElementById("editorVersionsCard");
    if (!versions.length) {
      body.innerHTML = '<tr><td colspan="3" class="text-center text-secondary small py-3">Belum ada versi tersimpan. Versi muncul setelah dokumen disunting.</td></tr>';
      card.classList.remove("d-none");
      return;
    }
    body.innerHTML = versions.map((v) => `
      <tr>
        <td class="text-secondary small text-nowrap">${escapeHtml(v.created_at)}</td>
        <td class="small">${escapeHtml(v.title)}</td>
        <td class="text-end pe-3">
          <button class="btn btn-outline-secondary btn-sm" onclick="restoreDocumentVersion(${docId}, ${v.id})">Pulihkan</button>
        </td>
      </tr>
    `).join("");
    card.classList.remove("d-none");
  } catch (err) {
    body.innerHTML = '<tr><td colspan="3" class="text-center text-danger small py-3">Gagal memuat riwayat versi.</td></tr>';
  }
}

async function restoreDocumentVersion(docId, versionId) {
  if (!confirm("Pulihkan dokumen ke versi ini? Isi saat ini akan disimpan sebagai versi baru.")) return;
  try {
    const res = await apiFetch(`/api/documents/${docId}/versions/${versionId}/restore`, { method: "POST" });
    const out = await res.json();
    if (!res.ok) throw new Error(out.detail || "Gagal memulihkan versi.");
    showAlert("Dokumen berhasil dipulihkan ke versi lama dan file dirender ulang.");
    await openDocumentEditor(docId);
    loadDocuments();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function shareDocument(id) {
  try {
    const res = await apiFetch(`/api/documents/${id}/share`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal membuat tautan berbagi.");
    const link = data.share_url;
    try {
      await navigator.clipboard.writeText(link);
      showAlert(`Tautan berbagi disalin (berlaku s.d. ${data.expires_at}).`);
    } catch {
      prompt(`Tautan berbagi (berlaku s.d. ${data.expires_at}):`, link);
    }
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function importSoalFromEditor() {
  if (!currentEditingId || !currentEditingData) return;
  const btn = document.getElementById("soalImportBtn");
  const fileInput = document.getElementById("soalImportFile");
  const text = document.getElementById("soalImportText").value;
  const file = fileInput.files[0];
  if (!file && !text.trim()) return showAlert("Pilih file soal atau tempel teks soal terlebih dahulu.", "error");
  btn.disabled = true;
  try {
    const fd = new FormData();
    if (file) fd.append("file", file);
    fd.append("text", text);
    const res = await apiFetch("/api/soal/import", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengimpor soal.");
    const existing = currentEditingData.pilihan_ganda || [];
    const merged = existing.concat((data.items || []).map((q, idx) => ({
      nomor: existing.length + idx + 1,
      indikator: q.indikator || "Impor soal lama",
      level_kognitif: "C2",
      tingkat_kesulitan: "Sedang",
      pertanyaan: q.pertanyaan,
      opsi_a: q.opsi_a,
      opsi_b: q.opsi_b,
      opsi_c: q.opsi_c,
      opsi_d: q.opsi_d,
      opsi_e: q.opsi_e || "",
      kunci_jawaban: q.kunci_jawaban || "A",
      pembahasan: q.pembahasan || "",
      skor: 1,
    })));
    currentEditingData.pilihan_ganda = merged;
    if (currentEditorDetail) currentEditorDetail.data = currentEditingData;
    document.getElementById("soalImportText").value = "";
    fileInput.value = "";
    openSoalEditor(currentEditorDetail);
    showAlert(`${data.count} soal berhasil diimpor. Klik Simpan & Render Ulang untuk menyimpan.`);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function openRppEditor(detail) {
  document.getElementById("editorRppBadge").textContent = detail.display_filename;
  document.getElementById("edMapel").value = detail.data.identitas.mata_pelajaran || "";
  document.getElementById("edTopik").value = detail.data.identitas.topik_materi || "";
  document.getElementById("edCP").value = detail.data.komponen_inti.capaian_pembelajaran || "";
  document.getElementById("edTP").value = (detail.data.komponen_inti.tujuan_pembelajaran || []).join("\n");
  document.getElementById("edBermakna").value = detail.data.komponen_inti.pemahaman_bermakna || "";
  document.getElementById("edRingkasan").value = detail.data.lampiran.ringkasan_materi || "";
  document.getElementById("edLKPD").value = (detail.data.lampiran.tugas_lkpd || []).join("\n");
  document.getElementById("edRppDownloadLink").href = detail.download_url;
  const edPdfLink = document.getElementById("edRppDownloadPdfLink");
  if (detail.download_pdf_url) {
    edPdfLink.href = detail.download_pdf_url;
    edPdfLink.classList.remove("d-none");
  } else {
    edPdfLink.classList.add("d-none");
  }
  const card = document.getElementById("editorRppCard");
  card.classList.remove("d-none");
  card.scrollIntoView({ behavior: "smooth" });
}

async function saveEditedRpp() {
  if (!currentEditingId || !currentEditingData) return;
  const btn = document.getElementById("saveRppEditBtn");
  btn.disabled = true;

  currentEditingData.identitas.mata_pelajaran = document.getElementById("edMapel").value.trim();
  currentEditingData.identitas.topik_materi = document.getElementById("edTopik").value.trim();
  currentEditingData.komponen_inti.capaian_pembelajaran = document.getElementById("edCP").value.trim();
  currentEditingData.komponen_inti.tujuan_pembelajaran = document.getElementById("edTP").value
    .split("\n").map((s) => s.trim()).filter(Boolean);
  currentEditingData.komponen_inti.pemahaman_bermakna = document.getElementById("edBermakna").value.trim();
  currentEditingData.lampiran.ringkasan_materi = document.getElementById("edRingkasan").value.trim();
  currentEditingData.lampiran.tugas_lkpd = document.getElementById("edLKPD").value
    .split("\n").map((s) => s.trim()).filter(Boolean);

  try {
    const res = await apiFetch(`/api/documents/${currentEditingId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentEditingData),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.detail || "Gagal menyimpan perubahan.");
    if (out.download_pdf_url) {
      const pdfLink = document.getElementById("edRppDownloadPdfLink");
      pdfLink.href = out.download_pdf_url;
      pdfLink.classList.remove("d-none");
    }
    showAlert("Perubahan RPP disimpan dan file Word (.docx) & PDF (.pdf) dirender ulang.");
    loadDocuments();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function regenerateRppSection() {
  if (!currentEditingId) return;
  const bagian = document.getElementById("edRegenBagian").value;
  const btn = document.getElementById("regenRppBtn");
  btn.disabled = true;
  try {
    const res = await apiFetch(`/api/documents/${currentEditingId}/regenerate-section`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bagian }),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.detail || "Gagal menyusun ulang bagian RPP.");
    showAlert(`Bagian '${bagian}' berhasil disusun ulang (${out.provider_used}) dan file dirender ulang.`);
    await openDocumentEditor(currentEditingId);
    loadDocuments();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function openSoalEditor(detail) {
  document.getElementById("editorSoalBadge").textContent = detail.display_filename;
  document.getElementById("edSoalMapel").value = detail.data.identitas.mata_pelajaran || "";
  document.getElementById("edSoalTopik").value = detail.data.identitas.topik_materi || "";
  document.getElementById("edSoalDownloadDocx").href = detail.download_url;
  document.getElementById("edSoalDownloadXlsx").href = detail.download_xlsx_url || "#";

  const container = document.getElementById("edSoalItemsContainer");
  let html = "";

  const pgList = detail.data.pilihan_ganda || [];
  if (pgList.length) {
    html += `<div class="section-divider">Bagian A — Pilihan Ganda (${pgList.length} Soal)</div>`;
    pgList.forEach((s, i) => {
      const hasE = Boolean(s.opsi_e && s.opsi_e.trim());
      html += `
        <div class="editor-item-box" data-pg-index="${i}">
          <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
            <strong class="small">PG No. ${s.nomor}</strong>
            <span class="badge text-bg-secondary">${escapeHtml(s.level_kognitif)} · ${escapeHtml(s.tingkat_kesulitan)} · Kunci: ${escapeHtml(s.kunci_jawaban)}</span>
          </div>
          <div class="mb-2"><label class="form-label">Pertanyaan</label><textarea class="form-control ed-pg-q" rows="2">${escapeHtml(s.pertanyaan)}</textarea></div>
          <div class="row g-2 mb-2">
            <div class="col-md-6"><label class="form-label">Opsi A</label><input type="text" class="form-control ed-pg-a" value="${escapeHtml(s.opsi_a)}" /></div>
            <div class="col-md-6"><label class="form-label">Opsi B</label><input type="text" class="form-control ed-pg-b" value="${escapeHtml(s.opsi_b)}" /></div>
            <div class="col-md-6"><label class="form-label">Opsi C</label><input type="text" class="form-control ed-pg-c" value="${escapeHtml(s.opsi_c)}" /></div>
            <div class="col-md-6"><label class="form-label">Opsi D</label><input type="text" class="form-control ed-pg-d" value="${escapeHtml(s.opsi_d)}" /></div>
            ${hasE ? `<div class="col-md-6"><label class="form-label">Opsi E</label><input type="text" class="form-control ed-pg-e" value="${escapeHtml(s.opsi_e)}" /></div>` : ""}
            <div class="col-md-6"><label class="form-label">Kunci Jawaban (A–E)</label><input type="text" class="form-control ed-pg-kunci" maxlength="1" value="${escapeHtml(s.kunci_jawaban)}" /></div>
          </div>
          <div><label class="form-label">Pembahasan</label><input type="text" class="form-control ed-pg-bahas" value="${escapeHtml(s.pembahasan)}" /></div>
        </div>
      `;
    });
  }

  const urList = detail.data.uraian || [];
  if (urList.length) {
    html += `<div class="section-divider">Bagian B — Uraian (${urList.length} Soal)</div>`;
    urList.forEach((u, i) => {
      html += `
        <div class="editor-item-box" data-ur-index="${i}">
          <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
            <strong class="small">Uraian No. ${u.nomor}</strong>
            <span class="badge text-bg-secondary">${escapeHtml(u.level_kognitif)} · ${escapeHtml(u.tingkat_kesulitan)} · Skor Maks: ${u.skor_maksimal}</span>
          </div>
          <div class="mb-2"><label class="form-label">Pertanyaan Uraian</label><textarea class="form-control ed-ur-q" rows="2">${escapeHtml(u.pertanyaan)}</textarea></div>
          <div class="mb-2"><label class="form-label">Kunci Jawaban Ideal</label><textarea class="form-control ed-ur-kunci" rows="2">${escapeHtml(u.kunci_jawaban)}</textarea></div>
          <div><label class="form-label">Pedoman Penskoran</label><input type="text" class="form-control ed-ur-pedoman" value="${escapeHtml(u.pedoman_penskoran)}" /></div>
        </div>
      `;
    });
  }

  container.innerHTML = html;
  const card = document.getElementById("editorSoalCard");
  card.classList.remove("d-none");
  card.scrollIntoView({ behavior: "smooth" });
}

async function saveEditedSoal() {
  if (!currentEditingId || !currentEditingData) return;
  const btn = document.getElementById("saveSoalEditBtn");
  btn.disabled = true;

  currentEditingData.identitas.mata_pelajaran = document.getElementById("edSoalMapel").value.trim();
  currentEditingData.identitas.topik_materi = document.getElementById("edSoalTopik").value.trim();

  document.querySelectorAll("[data-pg-index]").forEach((box) => {
    const idx = Number(box.getAttribute("data-pg-index"));
    const item = currentEditingData.pilihan_ganda[idx];
    item.pertanyaan = box.querySelector(".ed-pg-q").value.trim();
    item.opsi_a = box.querySelector(".ed-pg-a").value.trim();
    item.opsi_b = box.querySelector(".ed-pg-b").value.trim();
    item.opsi_c = box.querySelector(".ed-pg-c").value.trim();
    item.opsi_d = box.querySelector(".ed-pg-d").value.trim();
    const optE = box.querySelector(".ed-pg-e");
    if (optE) item.opsi_e = optE.value.trim();
    item.kunci_jawaban = (box.querySelector(".ed-pg-kunci").value.trim().toUpperCase() || "A").slice(0, 1);
    item.pembahasan = box.querySelector(".ed-pg-bahas").value.trim();
  });

  document.querySelectorAll("[data-ur-index]").forEach((box) => {
    const idx = Number(box.getAttribute("data-ur-index"));
    const item = currentEditingData.uraian[idx];
    item.pertanyaan = box.querySelector(".ed-ur-q").value.trim();
    item.kunci_jawaban = box.querySelector(".ed-ur-kunci").value.trim();
    item.pedoman_penskoran = box.querySelector(".ed-ur-pedoman").value.trim();
  });

  try {
    const res = await apiFetch(`/api/soal/${currentEditingId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentEditingData),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.detail || "Gagal menyimpan Bank Soal.");
    showAlert("Perubahan Bank Soal disimpan, file Word (.docx) & Excel (.xlsx) dirender ulang.");
    loadDocuments();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function openPptEditor(detail) {
  document.getElementById("editorPptBadge").textContent = detail.display_filename;
  document.getElementById("edPptJudul").value = detail.data.judul_presentasi || "";
  document.getElementById("edPptSubjudul").value = detail.data.subjudul || "";
  document.getElementById("edPptTema").value = detail.data.tema_warna || "navy";
  document.getElementById("edPptDownloadLink").href = detail.download_pptx_url;

  const pdfLink = document.getElementById("edPptDownloadPdfLink");
  pdfLink.href = detail.download_pdf_url || "#";
  pdfLink.classList.toggle("d-none", !detail.download_pdf_url);

  const container = document.getElementById("edPptSlidesContainer");
  const slides = detail.data.slides || [];
  container.innerHTML = slides.map((s, i) => `
    <div class="editor-item-box" data-slide-index="${i}">
      <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
        <strong class="small">Slide ${i + 2} — ${escapeHtml(s.judul)}</strong>
        <span class="badge text-bg-warning">${escapeHtml((s.tipe || "materi").toUpperCase())}</span>
      </div>
      <div class="mb-2"><label class="form-label">Judul Slide</label><input type="text" class="form-control ed-ppt-judul" value="${escapeHtml(s.judul)}" /></div>
      <div class="mb-2"><label class="form-label">Poin Utama (1 poin per baris)</label><textarea class="form-control ed-ppt-poin" rows="3">${escapeHtml((s.poin || []).join("\n"))}</textarea></div>
      <div class="row g-2">
        <div class="col-md-6"><label class="form-label">Kotak Sorotan / Contoh</label><textarea class="form-control ed-ppt-sorotan" rows="2">${escapeHtml(s.kotak_sorotan || "")}</textarea></div>
        <div class="col-md-6"><label class="form-label">Catatan Guru (Speaker Notes)</label><textarea class="form-control ed-ppt-notes" rows="2">${escapeHtml(s.catatan_guru || "")}</textarea></div>
      </div>
    </div>
  `).join("");

  const card = document.getElementById("editorPptCard");
  card.classList.remove("d-none");
  card.scrollIntoView({ behavior: "smooth" });
}

async function saveEditedPpt() {
  if (!currentEditingId || !currentEditingData) return;
  const btn = document.getElementById("savePptEditBtn");
  btn.disabled = true;

  currentEditingData.judul_presentasi = document.getElementById("edPptJudul").value.trim();
  currentEditingData.subjudul = document.getElementById("edPptSubjudul").value.trim();
  currentEditingData.tema_warna = document.getElementById("edPptTema").value;

  document.querySelectorAll("[data-slide-index]").forEach((box) => {
    const idx = Number(box.getAttribute("data-slide-index"));
    const slide = currentEditingData.slides[idx];
    slide.judul = box.querySelector(".ed-ppt-judul").value.trim();
    slide.poin = box.querySelector(".ed-ppt-poin").value
      .split("\n").map((s) => s.trim()).filter(Boolean);
    slide.kotak_sorotan = box.querySelector(".ed-ppt-sorotan").value.trim();
    slide.catatan_guru = box.querySelector(".ed-ppt-notes").value.trim();
  });

  try {
    const res = await apiFetch(`/api/ppt/${currentEditingId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentEditingData),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.detail || "Gagal menyimpan Presentasi PPT.");

    if (out.download_pdf_url) {
      const pdfLink = document.getElementById("edPptDownloadPdfLink");
      pdfLink.href = out.download_pdf_url;
      pdfLink.classList.remove("d-none");
    }
    showAlert("Perubahan slide disimpan dan file PowerPoint (.pptx) & PDF (.pdf) dirender ulang.");
    loadDocuments();
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function deleteDocument(id) {
  if (!confirm("Hapus dokumen ini beserta seluruh file keluarannya?")) return;
  await apiFetch(`/api/documents/${id}`, { method: "DELETE" });
  if (currentEditingId === id) {
    document.getElementById("editorRppCard").classList.add("d-none");
    document.getElementById("editorSoalCard").classList.add("d-none");
    document.getElementById("editorPptCard").classList.add("d-none");
    document.getElementById("editorVersionsCard").classList.add("d-none");
  }
  loadDocuments();
}

// ================= COMMAND PALETTE (Ctrl/Cmd + K) =================
const COMMANDS = [
  { label: "Dashboard", hint: "Ringkasan ruang kerja", icon: "bi-grid", group: "Buka", run: () => switchTab("dashboard") },
  { label: "Paket Ajar 1-Klik", hint: "RPP, Bank Soal & PPT dalam satu ZIP", icon: "bi-box-seam", group: "Buka", run: () => switchTab("paket") },
  { label: "Satu Semester", hint: "Kalender, ATP, absensi, nilai, rapor", icon: "bi-calendar3", group: "Buka", run: () => switchTab("semester") },
  { label: "Modul Ajar / RPP", hint: "Generator RPP siap cetak", icon: "bi-file-earmark-word", group: "Buka", run: () => switchTab("rpp") },
  { label: "Bank Soal & Kisi-Kisi", hint: "Soal, kunci, kisi-kisi, pembahasan", icon: "bi-ui-checks-grid", group: "Buka", run: () => switchTab("soal") },
  { label: "Presentasi PPT", hint: "Slide 16:9 beserta speaker notes", icon: "bi-easel2", group: "Buka", run: () => switchTab("ppt") },
  { label: "Pustaka Modul", hint: "Unggah dan impor modul referensi", icon: "bi-folder2-open", group: "Buka", run: () => switchTab("modules") },
  { label: "Riwayat & Editor", hint: "Cari dokumen dan sunting isi", icon: "bi-clock-history", group: "Buka", run: () => switchTab("history") },
  { label: "Kop & Identitas", hint: "Sekolah, penyusun, logo, tanda tangan", icon: "bi-building-gear", group: "Atur", run: () => openProfileSettings(null) },
  { label: "Ganti tema", hint: "Terang atau gelap", icon: "bi-circle-half", group: "Aksi", run: () => toggleTheme() },
  { label: "Uji koneksi provider AI", hint: "Cek daftar model tanpa memotong kuota", icon: "bi-activity", group: "Aksi", run: () => { switchTab("dashboard"); pingProviders(); } },
];

let cmdFiltered = [];
let cmdActiveIndex = 0;

function setCommandActive(index) {
  if (index < 0 || index >= cmdFiltered.length) return;
  cmdActiveIndex = index;
  const items = document.querySelectorAll("#cmdList .cmd-item");
  items.forEach((el, i) => el.classList.toggle("active", i === index));
  const active = items[index];
  if (active) active.scrollIntoView({ block: "nearest" });
}

function renderCommandList(query) {
  const q = String(query || "").trim().toLowerCase();
  cmdFiltered = COMMANDS.filter((c) =>
    !q || `${c.label} ${c.hint || ""} ${c.group || ""}`.toLowerCase().includes(q)
  );
  cmdActiveIndex = 0;
  const list = document.getElementById("cmdList");
  if (!cmdFiltered.length) {
    list.innerHTML = `<div class="cmd-empty">Tidak ada alat yang cocok dengan "${escapeHtml(q)}".</div>`;
    return;
  }
  list.innerHTML = cmdFiltered.map((c, i) => `
    <button type="button" class="cmd-item${i === cmdActiveIndex ? " active" : ""}" data-index="${i}" role="option">
      <span class="cmd-icon"><i class="bi ${c.icon}"></i></span>
      <span class="cmd-text">
        <span class="cmd-label">${escapeHtml(c.label)}</span>
        ${c.hint ? `<span class="cmd-hint">${escapeHtml(c.hint)}</span>` : ""}
      </span>
      <span class="cmd-group">${escapeHtml(c.group || "")}</span>
    </button>
  `).join("");
  list.querySelectorAll(".cmd-item").forEach((btn) => {
    btn.addEventListener("click", () => runCommand(Number(btn.dataset.index)));
    btn.addEventListener("mousemove", () => setCommandActive(Number(btn.dataset.index)));
  });
}

function runCommand(index) {
  const cmd = cmdFiltered[index];
  if (!cmd) return;
  closeCommandPalette();
  cmd.run();
}

function openCommandPalette() {
  if (!document.getElementById("appShell").classList.contains("visible")) return;
  const overlay = document.getElementById("cmdPalette");
  overlay.hidden = false;
  document.body.classList.add("cmd-open");
  const input = document.getElementById("cmdInput");
  input.value = "";
  renderCommandList("");
  requestAnimationFrame(() => input.focus());
}

function closeCommandPalette() {
  const overlay = document.getElementById("cmdPalette");
  overlay.hidden = true;
  document.body.classList.remove("cmd-open");
}

document.getElementById("cmdInput").addEventListener("input", (e) => renderCommandList(e.target.value));
document.getElementById("cmdInput").addEventListener("keydown", (e) => {
  const total = Math.max(cmdFiltered.length, 1);
  if (e.key === "ArrowDown") {
    e.preventDefault();
    setCommandActive((cmdActiveIndex + 1) % total);
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    setCommandActive((cmdActiveIndex - 1 + total) % total);
  } else if (e.key === "Enter") {
    e.preventDefault();
    runCommand(cmdActiveIndex);
  }
});
document.getElementById("cmdPalette").addEventListener("mousedown", (e) => {
  if (e.target === document.getElementById("cmdPalette")) closeCommandPalette();
});
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (document.getElementById("cmdPalette").hidden) openCommandPalette();
    else closeCommandPalette();
  } else if (e.key === "Escape" && !document.getElementById("cmdPalette").hidden) {
    closeCommandPalette();
  }
});

// ================= PANEL HASIL & DRAWER EDITOR =================
function revealResult(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove("d-none", "result-pop");
  void el.offsetWidth;
  el.classList.add("result-pop");
  if (typeof el.scrollIntoView === "function") {
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

function closeEditorDrawer() {
  ["editorRppCard", "editorSoalCard", "editorPptCard", "editorVersionsCard"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.classList.add("d-none");
  });
  const drawerEl = document.getElementById("editorDrawer");
  const inst = drawerEl ? bootstrap.Offcanvas.getInstance(drawerEl) : null;
  if (inst) inst.hide();
}

(function moveEditorsIntoDrawer() {
  const body = document.getElementById("editorDrawerBody");
  if (!body) return;
  ["editorRppCard", "editorSoalCard", "editorPptCard", "editorVersionsCard"].forEach((id) => {
    const el = document.getElementById(id);
    if (el && el.parentElement !== body) body.appendChild(el);
  });
})();

// Inisialisasi awal
handleResetTokenFromUrl();
checkAuthStatus();
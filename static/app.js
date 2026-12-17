let currentUser = null;
let currentEditingId = null;
let currentEditingData = null;
let returnTabAfterProfileSave = null;
let deferredPrompt = null;
let allDocumentsCache = [];
let activeHistoryFilter = "all";

const TAB_TITLES = {
  dashboard: "Dashboard",
  paket: "Paket Ajar 1-Klik (.zip)",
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

applyTheme(localStorage.getItem("guru_ai_theme") || "dark");

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-bs-theme") || "dark";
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
  if (["modules", "paket", "rpp", "soal", "ppt"].includes(name)) loadModules();
  if (name === "history") loadDocuments();
  if (["dashboard", "profile", "paket", "rpp", "soal", "ppt"].includes(name)) loadProfile();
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
  document.getElementById("kpiBreakdown").textContent = `${s.rpp_count} RPP · ${s.soal_count} Soal · ${s.ppt_count} PPT`;
  document.getElementById("kpiPaket").textContent = s.paket_count;
  document.getElementById("kpiProviders").textContent =
    data.active_providers_count !== null ? `${data.active_providers_count} / 4` : "Aktif";

  const tbody = document.getElementById("dashRecentBody");
  if (!data.recent_documents || !data.recent_documents.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="3" class="text-center py-4">
          <div class="text-secondary small mb-2">Belum ada dokumen. Mulai dari mengunggah modul referensi Anda.</div>
          <button type="button" class="btn btn-outline-primary btn-sm" onclick="switchTab('modules')">
            <i class="bi bi-cloud-arrow-up me-1"></i>Unggah Modul Pertama
          </button>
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
  document.getElementById("logoKiriStatus").textContent = kop.logo_kiri ? "Terpasang" : "Belum ada";
  document.getElementById("logoKananStatus").textContent = kop.logo_kanan ? "Terpasang" : "Belum ada";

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

  const lk = document.getElementById("profLogoKiri").files[0];
  const lr = document.getElementById("profLogoKanan").files[0];
  if (lk) fd.append("logo_kiri", lk);
  if (lr) fd.append("logo_kanan", lr);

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
    tbody.innerHTML = `<tr><td colspan="5" class="text-center text-secondary py-4">Belum ada modul di pustaka akun Anda.</td></tr>`;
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
      <td>${escapeHtml(m.page_range)}</td>
      <td class="tabular-nums">${m.char_count.toLocaleString("id-ID")}</td>
      <td class="text-secondary small">${escapeHtml(m.preview)}...</td>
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

  try {
    const res = await apiFetch("/api/modules/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal mengunggah modul.");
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
    const res = await apiFetch("/api/paket/generate", {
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
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal menyusun Paket Ajar.");

    document.getElementById("paketResultCard").classList.remove("d-none");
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
    const res = await apiFetch("/api/rpp/generate", {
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
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal membuat RPP.");

    document.getElementById("rppResultCard").classList.remove("d-none");
    document.getElementById("rppResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${data.docx_filename}`;
    document.getElementById("rppDownloadLink").href = data.download_url;
    document.getElementById("rppOpenEditorBtn").onclick = () => {
      switchTab("history");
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
    const res = await apiFetch("/api/soal/generate", {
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
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal membuat Bank Soal.");

    const pgCount = (data.data.pilihan_ganda || []).length;
    const urCount = (data.data.uraian || []).length;
    document.getElementById("soalResultCard").classList.remove("d-none");
    document.getElementById("soalResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${pgCount} PG & ${urCount} Uraian · ${data.docx_filename}`;
    document.getElementById("soalDownloadDocx").href = data.download_url;
    document.getElementById("soalDownloadXlsx").href = data.download_xlsx_url;
    document.getElementById("soalOpenEditorBtn").onclick = () => {
      switchTab("history");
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
    const res = await apiFetch("/api/ppt/generate", {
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
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal membuat PPT.");

    document.getElementById("pptResultCard").classList.remove("d-none");
    document.getElementById("pptResultMeta").textContent =
      `Selesai dalam ${data.elapsed} detik (${data.provider_used}) · ${data.total_slides} slide · ${data.pptx_filename}`;
    document.getElementById("pptDownloadLink").href = data.download_pptx_url;
    document.getElementById("pptDownloadPdfLink").href = data.download_pdf_url;
    document.getElementById("pptOpenEditorBtn").onclick = () => {
      switchTab("history");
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
    if (activeHistoryFilter !== "all" && d.doc_type !== activeHistoryFilter) return false;
    if (!q) return true;
    const hay = `${d.title} ${d.mata_pelajaran} ${d.fase_kelas} ${d.display_filename}`.toLowerCase();
    return hay.includes(q);
  });

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center text-secondary py-4">Tidak ada dokumen yang cocok dengan filter saat ini.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map((d) => {
    const editBtn = d.doc_type !== "paket"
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
        <td><span class="badge text-bg-secondary bg-opacity-50 text-body">${escapeHtml(d.provider_used)}</span></td>
        <td class="text-end pe-3">
          <div class="d-inline-flex flex-wrap gap-1 justify-content-end">
            ${editBtn}${docxBtn}${xlsxBtn}${pptxBtn}${pdfBtn}${zipBtn}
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

  document.getElementById("editorRppCard").classList.add("d-none");
  document.getElementById("editorSoalCard").classList.add("d-none");
  document.getElementById("editorPptCard").classList.add("d-none");

  if (detail.doc_type === "soal") openSoalEditor(detail);
  else if (detail.doc_type === "ppt") openPptEditor(detail);
  else if (detail.doc_type === "rpp") openRppEditor(detail);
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
    showAlert("Perubahan RPP disimpan dan file Word (.docx) dirender ulang.");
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
  }
  loadDocuments();
}

// Inisialisasi awal
checkAuthStatus();
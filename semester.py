"""Logika perencanaan semester, absensi, analisis nilai, dan rapor (tanpa AI).

Semua fungsi di sini deterministik agar hasil bisa diuji dan tidak memakan kuota AI.
"""
import datetime
import re

STATUS_ABSENSI = ("hadir", "sakit", "izin", "alfa")
HARI_NAMA = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def parse_date(value: str) -> datetime.date:
    return datetime.date.fromisoformat(str(value).strip()[:10])


def parse_holidays(raw) -> list:
    """Terima daftar dict/teks atau teks per baris 'YYYY-MM-DD, Keterangan'."""
    result = []
    items = raw if isinstance(raw, list) else str(raw or "").splitlines()
    for item in items:
        if isinstance(item, dict):
            tanggal = str(item.get("tanggal", "")).strip()
            ket = str(item.get("keterangan", "")).strip()
        else:
            line = str(item).strip()
            if not line:
                continue
            parts = re.split(r"[,;|]", line, maxsplit=1)
            tanggal = parts[0].strip()
            ket = parts[1].strip() if len(parts) > 1 else ""
        try:
            d = parse_date(tanggal)
        except ValueError:
            continue
        result.append({"tanggal": d.isoformat(), "keterangan": ket or "Libur"})
    # Urutkan dan buang duplikat tanggal.
    unique = {}
    for h in result:
        unique[h["tanggal"]] = h
    return [unique[k] for k in sorted(unique)]


def build_weeks(start_date: str, end_date: str, holidays: list) -> list:
    """Bagi rentang semester menjadi minggu Kalender (Senin–Minggu) dan hitung hari efektif."""
    start = parse_date(start_date)
    end = parse_date(end_date)
    if end < start:
        raise ValueError("Tanggal akhir semester harus setelah tanggal mulai.")
    holiday_map = {h["tanggal"]: h["keterangan"] for h in holidays}
    weeks = []
    cursor = start - datetime.timedelta(days=start.weekday())
    minggu_ke = 0
    while cursor <= end:
        week_end = cursor + datetime.timedelta(days=6)
        minggu_ke += 1
        effective_days = 0
        libur = []
        for offset in range(6):  # Senin–Sabtu
            day = cursor + datetime.timedelta(days=offset)
            if day < start or day > end:
                continue
            iso = day.isoformat()
            if iso in holiday_map:
                libur.append({"tanggal": iso, "keterangan": holiday_map[iso]})
            else:
                effective_days += 1
        weeks.append(
            {
                "minggu_ke": minggu_ke,
                "mulai": max(cursor, start).isoformat(),
                "selesai": min(week_end, end).isoformat(),
                "hari_efektif": effective_days,
                "efektif": effective_days > 0,
                "libur": libur,
            }
        )
        cursor = week_end + datetime.timedelta(days=1)
    return weeks


def extract_topics(text: str, max_topics: int = 8, fallback: str = "Materi Pokok") -> list:
    """Ambil daftar topik dari teks modul: baris bernomor, judul bab/unit, atau kalimat awal."""
    topics = []
    seen = set()
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or len(line) < 3:
            continue
        line = re.sub(r"^[-•*]+\s*", "", line)
        match = re.match(r"^(?:Bab|BAB|Unit|UNIT|Topik|TOPIK|Materi|MATERI)?\s*\d+[\.\)]\s*(.+)$", line)
        candidate = ""
        if match:
            candidate = match.group(1).strip()
        elif len(line) <= 90 and line == line.upper() and any(ch.isalpha() for ch in line):
            candidate = line.title()
        if not candidate:
            continue
        candidate = re.sub(r"\s+", " ", candidate).strip(" .:-")
        if len(candidate) < 4 or len(candidate) > 90:
            continue
        key = candidate.lower()
        if key in seen:
            continue
        seen.add(key)
        topics.append(candidate)
        if len(topics) >= max_topics:
            break
    if len(topics) < 2:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", text or "")
        for sentence in sentences:
            candidate = re.sub(r"\s+", " ", sentence).strip(" .:")
            if len(candidate) < 8:
                continue
            candidate = candidate[:80]
            key = candidate.lower()
            if key in seen:
                continue
            seen.add(key)
            topics.append(candidate)
            if len(topics) >= max_topics:
                break
    if not topics:
        topics = [fallback]
    return topics


def split_cp(cp: str) -> list:
    """Pecah teks CP menjadi beberapa butir kalimat pendek."""
    parts = [p.strip(" .") for p in re.split(r"(?<=[.;])\s+|\n+", cp or "") if p.strip(" .")]
    return parts[:6] if parts else ["Peserta didik mampu memahami materi sesuai capaian pembelajaran."]


def build_planning(
    mata_pelajaran: str,
    fase_kelas: str,
    cp: str,
    topics: list,
    semester: int = 1,
    tahun_pelajaran: str = "2026/2027",
    weeks: list = None,
    jp_per_topik: int = 4,
) -> dict:
    """Susun ATP, Prota, dan Promes secara runtut dari CP, topik, dan kalender semester."""
    topics = [t for t in topics if str(t).strip()] or ["Materi Pokok"]
    jp_per_topik = max(1, min(40, int(jp_per_topik or 4)))
    weeks = weeks or []
    effective = [w for w in weeks if w.get("efektif")]
    total_weeks = len(effective) if effective else max(len(topics) + 2, 18)

    cp_points = split_cp(cp)
    atp = []
    for idx, topic in enumerate(topics[: max(1, total_weeks)], start=1):
        cp_item = cp_points[(idx - 1) % len(cp_points)]
        atp.append(
            {
                "no": idx,
                "elemen": mata_pelajaran or "Materi",
                "capaian_pembelajaran": cp_item,
                "tujuan_pembelajaran": [
                    f"Peserta didik mampu menjelaskan konsep {topic}.",
                    f"Peserta didik mampu menerapkan {topic} dalam pemecahan masalah kontekstual.",
                ],
                "materi": topic,
                "alokasi_jp": jp_per_topik,
                "asesmen": "Asesmen formatif (observasi & kuis) dan sumatif lingkup materi",
            }
        )

    # Sebar topik ke minggu efektif, sisakan 1 minggu tengah untuk STS dan 1 minggu akhir untuk SAS.
    n_weeks = len(effective) if effective else total_weeks
    reserve = n_weeks >= len(atp) + 2
    learning_weeks = n_weeks - 2 if reserve else n_weeks
    learning_weeks = max(1, learning_weeks)
    topics_used = atp[: min(len(atp), learning_weeks)]

    schedule = []  # (week_index, materi, kegiatan)
    if effective:
        week_indices = list(range(n_weeks))
        mid_index = n_weeks // 2
        available = [i for i in week_indices if not (reserve and i in (mid_index, n_weeks - 1))]
        # Bagi minggu secara berurutan untuk tiap topik.
        base = len(available) // len(topics_used)
        extra = len(available) % len(topics_used)
        pointer = 0
        for t_idx, entry in enumerate(topics_used):
            jumlah = base + (1 if t_idx < extra else 0)
            for _ in range(max(1, jumlah)):
                if pointer >= len(available):
                    break
                schedule.append((available[pointer], entry["materi"], "Pembelajaran & asesmen formatif"))
                pointer += 1
        if reserve:
            schedule.append((mid_index, "Sumatif Tengah Semester (STS)", "Asesmen sumatif tengah semester"))
            schedule.append((n_weeks - 1, "Sumatif Akhir Semester (SAS)", "Asesmen sumatif akhir semester"))
        schedule.sort(key=lambda item: item[0])
    else:
        for idx, entry in enumerate(topics_used):
            schedule.append((idx, entry["materi"], "Pembelajaran & asesmen formatif"))
        if reserve:
            schedule.append((n_weeks // 2, "Sumatif Tengah Semester (STS)", "Asesmen sumatif tengah semester"))
            schedule.append((n_weeks - 1, "Sumatif Akhir Semester (SAS)", "Asesmen sumatif akhir semester"))

    promes = []
    for week_idx, materi, kegiatan in schedule:
        if effective:
            w = effective[week_idx]
            promes.append(
                {
                    "minggu_ke": w["minggu_ke"],
                    "tanggal_mulai": w["mulai"],
                    "tanggal_selesai": w["selesai"],
                    "materi": materi,
                    "kegiatan": kegiatan,
                }
            )
        else:
            promes.append(
                {
                    "minggu_ke": week_idx + 1,
                    "tanggal_mulai": "",
                    "tanggal_selesai": "",
                    "materi": materi,
                    "kegiatan": kegiatan,
                }
            )

    prota = [
        {
            "no": entry["no"],
            "materi": entry["materi"],
            "alokasi_jp": entry["alokasi_jp"],
            "semester": int(semester),
            "keterangan": "Semester Ganjil" if int(semester) == 1 else "Semester Genap",
        }
        for entry in atp
    ]

    return {
        "identitas": {
            "mata_pelajaran": mata_pelajaran,
            "fase_kelas": fase_kelas,
            "semester": int(semester),
            "tahun_pelajaran": tahun_pelajaran,
            "capaian_pembelajaran": cp,
            "jumlah_minggu_efektif": len(effective) if effective else 0,
            "total_jp": sum(e["alokasi_jp"] for e in atp),
        },
        "atp": atp,
        "prota": prota,
        "promes": promes,
    }


def _predikat(nilai: float) -> str:
    if nilai >= 90:
        return "A"
    if nilai >= 80:
        return "B"
    if nilai >= 70:
        return "C"
    return "D"


def analyze_grades(students: list, grades: list, kktp: float = 75) -> dict:
    """Hitung rata-rata, predikat, dan ketuntasan tiap siswa per mata pelajaran."""
    by_student = {}
    for g in grades:
        by_student.setdefault(g["student_id"], {}).setdefault(g["mata_pelajaran"], []).append(g)

    hasil = []
    mapel_stats = {}
    for student in students:
        mapel_rows = []
        per_mapel = by_student.get(student["id"], {})
        all_values = []
        for mapel, items in sorted(per_mapel.items()):
            values = [float(i["nilai"]) for i in items]
            avg = round(sum(values) / len(values), 2) if values else 0.0
            batas = float(items[0].get("kktp") or kktp)
            tuntas = avg >= batas
            mapel_rows.append(
                {
                    "mata_pelajaran": mapel,
                    "nilai": [{"jenis": i["jenis"], "nilai": float(i["nilai"])} for i in items],
                    "rata_rata": avg,
                    "predikat": _predikat(avg),
                    "kktp": batas,
                    "tuntas": tuntas,
                }
            )
            all_values.append(avg)
            stat = mapel_stats.setdefault(mapel, {"nilai": [], "tuntas": 0, "remedial": 0})
            stat["nilai"].append(avg)
            stat["tuntas" if tuntas else "remedial"] += 1
        avg_all = round(sum(all_values) / len(all_values), 2) if all_values else 0.0
        hasil.append(
            {
                "student_id": student["id"],
                "nis": student.get("nis", ""),
                "nama": student["nama"],
                "kelas": student.get("kelas", ""),
                "rata_rata": avg_all,
                "predikat": _predikat(avg_all),
                "mapel": mapel_rows,
            }
        )

    mapel_summary = []
    for mapel, stat in sorted(mapel_stats.items()):
        rata = round(sum(stat["nilai"]) / len(stat["nilai"]), 2) if stat["nilai"] else 0.0
        mapel_summary.append(
            {
                "mata_pelajaran": mapel,
                "rata_rata": rata,
                "nilai_tertinggi": max(stat["nilai"]) if stat["nilai"] else 0.0,
                "nilai_terendah": min(stat["nilai"]) if stat["nilai"] else 0.0,
                "tuntas": stat["tuntas"],
                "remedial": stat["remedial"],
            }
        )

    semua_nilai = [h["rata_rata"] for h in hasil if h["mapel"]]
    kelas_avg = round(sum(semua_nilai) / len(semua_nilai), 2) if semua_nilai else 0.0
    return {
        "kktp": float(kktp),
        "kelas_rata_rata": kelas_avg,
        "predikat_kelas": _predikat(kelas_avg),
        "tuntas_count": sum(1 for h in hasil if h["mapel"] and all(m["tuntas"] for m in h["mapel"])),
        "remedial_count": sum(1 for h in hasil if any(not m["tuntas"] for m in h["mapel"])),
        "mapel": mapel_summary,
        "students": hasil,
    }


def build_rapor(
    profile: dict,
    students: list,
    grades: list,
    attendance_rows: list,
    semester: int = 1,
    tahun_pelajaran: str = "2026/2027",
    kelas: str = "",
    kktp: float = 75,
    catatan: str = "",
    wali_kelas: str = "",
) -> dict:
    """Gabungkan profil, nilai, dan absensi menjadi data rapor per siswa."""
    analysis = analyze_grades(students, grades, kktp)
    wali = wali_kelas.strip() or profile.get("nama_penyusun", "")
    absensi_map = {a["student_id"]: a for a in attendance_rows}
    rapor = []
    for item in analysis["students"]:
        absen = absensi_map.get(item["student_id"], {})
        hadir = int(absen.get("hadir", 0) or 0)
        sakit = int(absen.get("sakit", 0) or 0)
        izin = int(absen.get("izin", 0) or 0)
        alfa = int(absen.get("alfa", 0) or 0)
        total = hadir + sakit + izin + alfa
        persen = round((hadir / total) * 100, 1) if total else 0.0
        auto_note = (
            "Pertahankan prestasi dan tingkatkan kemandirian belajar."
            if item["mapel"] and all(m["tuntas"] for m in item["mapel"])
            else "Perlu bimbingan tambahan pada materi yang belum tuntas."
        )
        rapor.append(
            {
                "student_id": item["student_id"],
                "nis": item["nis"],
                "nama": item["nama"],
                "kelas": item["kelas"] or kelas,
                "sekolah": profile.get("satuan_pendidikan", ""),
                "tahun_pelajaran": tahun_pelajaran,
                "semester": int(semester),
                "nilai": item["mapel"],
                "rata_rata": item["rata_rata"],
                "predikat": item["predikat"],
                "absensi": {
                    "hadir": hadir,
                    "sakit": sakit,
                    "izin": izin,
                    "alfa": alfa,
                    "total": total,
                    "persen_hadir": persen,
                },
                "catatan": catatan.strip() or auto_note,
                "wali_kelas": wali,
                "kepala_sekolah": profile.get("nama_kepala_sekolah", ""),
            }
        )
    return {
        "semester": int(semester),
        "tahun_pelajaran": tahun_pelajaran,
        "kelas": kelas,
        "kktp": float(kktp),
        "sekolah": profile.get("satuan_pendidikan", ""),
        "wali_kelas": wali,
        "kepala_sekolah": profile.get("nama_kepala_sekolah", ""),
        "siswa": rapor,
    }

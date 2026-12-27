"""Parser sederhana bank soal dari teks (DOCX/TXT/PDF) untuk impor soal lama."""
import re

_QUESTION_RE = re.compile(r"^\s*(\d+)\s*[.)]\s+(.*)$")
_OPTION_RE = re.compile(r"^\s*([A-Ea-e])\s*[.)]\s+(.*)$")
_KEY_RE = re.compile(r"(?:kunci(?:\s+jawaban)?|jawaban)\s*[:：=]\s*([A-Ea-e])\b", re.IGNORECASE)


def _flush(current: dict, out: list):
    if not current:
        return
    question = " ".join(current["pertanyaan"]).strip()
    if len(question) < 5:
        return
    opts = current["opsi"]
    if len(opts) < 2:
        return
    kunci = (current["kunci"] or "A").upper()
    if kunci not in opts:
        kunci = "A" if "A" in opts else sorted(opts.keys())[0]
    had_e = "E" in opts
    out.append({
        "nomor_lama": current["nomor"],
        "pertanyaan": question,
        "opsi_a": opts.get("A", ""),
        "opsi_b": opts.get("B", ""),
        "opsi_c": opts.get("C", ""),
        "opsi_d": opts.get("D", ""),
        "opsi_e": opts.get("E", "") if had_e else "",
        "kunci_jawaban": kunci,
        "pembahasan": current["pembahasan"].strip(),
    })


def parse_questions_from_text(text: str) -> list:
    """Ubah teks soal bernomor (1. pertanyaan, A) opsi, dst.) menjadi daftar soal pilihan ganda."""
    questions = []
    current = None
    last_field = None

    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            last_field = None
            continue

        key_match = _KEY_RE.search(line)
        if key_match and current:
            current["kunci"] = key_match.group(1).upper()
            continue

        opt_match = _OPTION_RE.match(line)
        if opt_match and current and opt_match.group(1).upper() not in current["opsi"]:
            letter = opt_match.group(1).upper()
            current["opsi"][letter] = opt_match.group(2).strip()
            last_field = f"opsi_{letter}"
            continue

        q_match = _QUESTION_RE.match(line)
        if q_match:
            _flush(current, questions)
            current = {
                "nomor": int(q_match.group(1)),
                "pertanyaan": [q_match.group(2).strip()],
                "opsi": {},
                "kunci": "",
                "pembahasan": "",
            }
            last_field = "pertanyaan"
            continue

        if not current:
            continue

        lower = line.lower()
        if lower.startswith("pembahasan") or lower.startswith("penjelasan"):
            current["pembahasan"] = re.sub(r"^(pembahasan|penjelasan)\s*[:：]?\s*", "", line, flags=re.IGNORECASE)
            last_field = "pembahasan"
        elif last_field == "pembahasan":
            current["pembahasan"] += " " + line
        elif last_field and last_field.startswith("opsi_"):
            letter = last_field.split("_")[1]
            current["opsi"][letter] = (current["opsi"].get(letter, "") + " " + line).strip()
        else:
            current["pertanyaan"].append(line)

    _flush(current, questions)
    return questions

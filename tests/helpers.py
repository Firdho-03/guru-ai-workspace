INVITE_CODE = "undangan-uji"

_counter = {"n": 0}


def unique_email(prefix: str = "guru") -> str:
    _counter["n"] += 1
    return f"{prefix}{_counter['n']}@example.com"


def register_user(client, email=None, password="rahasia123", full_name="Guru Uji", invite_code=INVITE_CODE):
    email = email or unique_email()
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "invite_code": invite_code,
        },
    )
    assert res.status_code == 200, res.text
    return email


def profile_form(satuan="SMA Negeri 1 Uji", penyusun="Siti Rahma, S.Pd.") -> dict:
    return {
        "instansi": "Dinas Pendidikan",
        "satuan_pendidikan": satuan,
        "alamat": "Jl. Uji No. 1",
        "kontak": "telp 123",
        "nama_penyusun": penyusun,
        "nip_penyusun": "19800101",
        "nama_kepala_sekolah": "Drs. Kepala",
        "nip_kepala_sekolah": "19700101",
        "kota": "Bekasi",
        "tahun_pelajaran": "2026/2027",
    }


def set_profile(client, satuan="SMA Negeri 1 Uji", penyusun="Siti Rahma, S.Pd."):
    res = client.post("/api/profile", data=profile_form(satuan, penyusun))
    assert res.status_code == 200, res.text
    return res.json()


def upload_sample_module(client, name="modul.txt"):
    text = "Modul ajar matematika persamaan linear untuk kelas sepuluh. " * 5
    res = client.post(
        "/api/modules/upload",
        files={"file": (name, text.strip().encode("utf-8"), "text/plain")},
        data={"start_page": "1"},
    )
    assert res.status_code == 200, res.text
    return res.json()["module"]["id"], text.strip()

import time

import auth
from rate_limit import SlidingWindowRateLimiter


def test_hash_password_memakai_salt_acak_dan_bisa_diverifikasi():
    first = auth.hash_password("rahasia123")
    second = auth.hash_password("rahasia123")

    assert first.startswith("pbkdf2_sha256$260000$")
    assert first != second
    assert auth.verify_password("rahasia123", first)
    assert not auth.verify_password("salah", first)


def test_verify_password_menolak_hash_rusak_atau_scheme_lain():
    assert not auth.verify_password("rahasia123", "bukan-hash")
    assert not auth.verify_password("rahasia123", "md5$1$salt$hash")


def test_generate_session_token_unik_dan_cukup_panjang():
    tokens = {auth.generate_session_token() for _ in range(50)}
    assert len(tokens) == 50
    assert all(len(t) >= 40 for t in tokens)


def test_rate_limiter_membatasi_dan_mereset_jendela():
    limiter = SlidingWindowRateLimiter()

    assert limiter.allow("ip-1", 2, 60)
    assert limiter.allow("ip-1", 2, 60)
    assert not limiter.allow("ip-1", 2, 60)
    assert limiter.allow("ip-2", 2, 60)

    # Setelah jendela habis, izin kembali tersedia.
    time.sleep(0.05)
    assert limiter.allow("ip-1", 2, 0.01)

    limiter.reset()
    assert limiter.allow("ip-1", 2, 60)

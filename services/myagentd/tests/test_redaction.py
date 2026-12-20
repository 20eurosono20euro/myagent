"""Redazione: segreti registrati, pattern, strutture, mascheramento/fingerprint."""

from __future__ import annotations

from myagentd.core.redaction import (
    REDACTED,
    Redactor,
    default_redactor,
    fingerprint_secret,
    mask_secret,
    redact_mapping,
)

SECRET = "sk-super-segreto-0123456789abcdef"


def test_registered_secret_is_redacted_everywhere() -> None:
    redactor = Redactor()
    redactor.register(SECRET)
    text = f"errore con chiave {SECRET} nel corpo"
    redacted = redactor.redact_text(text)
    assert SECRET not in redacted
    assert redacted == f"errore con chiave {REDACTED} nel corpo"


def test_short_values_are_not_registered() -> None:
    redactor = Redactor()
    redactor.register("abc")
    assert redactor.redact_text("abc def") == "abc def"


def test_register_none_and_empty() -> None:
    redactor = Redactor()
    redactor.register(None)
    redactor.register("")
    assert redactor.redact_text("testo normale") == "testo normale"


def test_patterns_redact_bearer_and_keys() -> None:
    redactor = Redactor()
    bearer = redactor.redact_text("Authorization: Bearer abcdefghijklmnop")
    assert "abcdefghijklmnop" not in bearer
    assert "[REDACTED]" in bearer
    key = redactor.redact_text("usa sk-abcdefgh12345678 per la chiamata")
    assert "sk-abcdefgh12345678" not in key
    kv = redactor.redact_text('api_key="abc123456789" token: xyz987654321')
    assert "abc123456789" not in kv
    assert "xyz987654321" not in kv


def test_redact_mapping_by_key_name() -> None:
    redactor = Redactor()
    data = {
        "user": "mario",
        "api_key": "k1",
        "secret": "s1",
        "access_token": "t1",
        "password": "p1",
        "wrapped_dek": "b64",
        "nested": {"passphrase": "pp", "note": f"chiave {SECRET}"},
        "items": [{"refresh_token": "r1"}, "ok"],
        "count": 3,
    }
    redactor.register(SECRET)
    out = redactor.redact(data)
    assert out["user"] == "mario"
    assert out["api_key"] == REDACTED
    assert out["secret"] == REDACTED
    assert out["access_token"] == REDACTED
    assert out["password"] == REDACTED
    assert out["wrapped_dek"] == REDACTED
    assert out["nested"]["passphrase"] == REDACTED
    assert out["nested"]["note"] == f"chiave {REDACTED}"
    assert out["items"] == [{"refresh_token": REDACTED}, "ok"]
    assert out["count"] == 3
    assert SECRET not in repr(out)


def test_usage_counters_are_not_treated_as_secrets() -> None:
    redactor = Redactor()
    data = {
        "tokens": {"tokens_in": 5, "tokens_out": 2, "tokens_cache": 0},
        "access_token": "at_x",
        "refresh_token": "rt_y",
        "token": "t",
        "id_token": "i",
        "token_hash": "hash-non-segreto",
    }
    out = redactor.redact(data)
    assert out["tokens"] == {"tokens_in": 5, "tokens_out": 2, "tokens_cache": 0}
    assert out["access_token"] == REDACTED
    assert out["refresh_token"] == REDACTED
    assert out["token"] == REDACTED
    assert out["id_token"] == REDACTED
    assert out["token_hash"] == "hash-non-segreto"


def test_redact_handles_bytes_and_unknown_objects() -> None:
    redactor = Redactor()
    assert redactor.redact(b"raw-bytes") == "<9 bytes>"
    assert redactor.redact(3.14) == 3.14
    assert redactor.redact(None) is None
    assert redactor.redact(True) is True


def test_clear_and_default_redactor() -> None:
    neutral = "valore-neutro-senza-pattern-987654"
    redactor = Redactor()
    redactor.register(neutral)
    assert neutral not in redactor.redact_text(neutral)
    redactor.clear()
    assert redactor.redact_text(neutral) == neutral

    default_redactor.register(neutral)
    try:
        assert neutral not in redact_mapping({"x": neutral})
        assert neutral not in redact_mapping({"x": neutral}, Redactor())
    finally:
        default_redactor.clear()


def test_mask_secret() -> None:
    assert mask_secret("sk-1234567890abcdef") == "sk-…cdef"
    assert mask_secret("12345678") == "12…78"
    assert mask_secret("short") == "…"
    assert SECRET not in mask_secret(SECRET)


def test_fingerprint_is_stable_and_not_reversible() -> None:
    fp1 = fingerprint_secret(SECRET)
    fp2 = fingerprint_secret(SECRET)
    assert fp1 == fp2
    assert fp1.startswith("sha256:")
    assert len(fp1) == len("sha256:") + 16
    assert SECRET not in fp1
    assert fingerprint_secret(SECRET + "x") != fp1

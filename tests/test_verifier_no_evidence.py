"""Missing evidence never causes a provider request or a SUPPORTED verdict."""
from hallucination import verifier


def _claim(verifiable=True):
    return {"claim": "Synthetic source requires approval.",
            "claim_type": "other", "verifiable": verifiable}


def _forbid_provider(*args, **kwargs):
    raise AssertionError("Offline test attempted a provider request")


def test_no_claims_skips_provider(monkeypatch):
    monkeypatch.setattr(verifier, "call_with_cached_system", _forbid_provider)
    assert verifier.verify_claims([], "Synthetic context") == []


def test_nonverifiable_claim_skips_provider(monkeypatch):
    monkeypatch.setattr(verifier, "call_with_cached_system", _forbid_provider)
    output = verifier.verify_claims([_claim(False)], "Synthetic context")
    assert len(output) == 1
    assert output[0]["verdict"] == "UNVERIFIED"


def test_empty_context_keeps_every_claim_unverified(monkeypatch):
    monkeypatch.setattr(verifier, "call_with_cached_system", _forbid_provider)
    output = verifier.verify_claims([_claim(), _claim(False)], " \n")
    assert len(output) == 2
    assert all(item["verdict"] == "UNVERIFIED" for item in output)
    assert all(item["confidence"] == "Low" for item in output)

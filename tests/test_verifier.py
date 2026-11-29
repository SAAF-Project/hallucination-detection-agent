"""Verifier guarantees (no API key: the model call is replaced).

CO-1 of AUDIT-CRITERIA.md: a claim is SUPPORTED only from retrieved context,
never from the model's own knowledge. With no context the verifier must not
call the model at all; with context, whatever the model returns is coerced
into the three allowed verdicts.
"""
import json

import pytest

from hallucination import verifier

TRUE_CLAIM = {"claim": "GDPR Article 32", "claim_type": "standard_reference", "verifiable": True}
NARRATIVE = {"claim": "access reviews were late", "claim_type": "other", "verifiable": False}


@pytest.fixture
def no_model(monkeypatch):
    def fail(**kwargs):
        raise AssertionError("the model must not be called")
    monkeypatch.setattr(verifier, "call_with_cached_system", fail)


def _model_returns(monkeypatch, verdicts):
    sent = {}

    def fake(**kwargs):
        sent.update(kwargs)
        return json.dumps(verdicts)
    monkeypatch.setattr(verifier, "call_with_cached_system", fake)
    return sent


@pytest.mark.parametrize("context", ["", "   \n\t"])
def test_true_claim_with_empty_context_is_unverified_without_a_model_call(no_model, context):
    out = verifier.verify_claims([TRUE_CLAIM], context)
    assert out[0]["verdict"] == "UNVERIFIED"
    assert out[0]["confidence"] == "Low"


def test_non_verifiable_claims_never_reach_the_model(no_model):
    out = verifier.verify_claims([NARRATIVE], "GDPR Article 32: security of processing.")
    assert [v["verdict"] for v in out] == ["UNVERIFIED"]


def test_only_verifiable_claims_are_sent_and_order_is_kept(monkeypatch):
    sent = _model_returns(monkeypatch, [{"verdict": "SUPPORTED", "confidence": "High"}])
    out = verifier.verify_claims([NARRATIVE, TRUE_CLAIM], "GDPR Article 32: security of processing.")
    assert [v["verdict"] for v in out] == ["UNVERIFIED", "SUPPORTED"]
    assert "GDPR Article 32" in sent["user_message"]
    assert "access reviews were late" not in sent["user_message"]


def test_unknown_verdict_from_the_model_falls_back_to_unverified(monkeypatch):
    _model_returns(monkeypatch, [{"verdict": "PROBABLY_FINE", "confidence": "Certain"}])
    out = verifier.verify_claims([TRUE_CLAIM], "some context")
    assert out[0]["verdict"] == "UNVERIFIED"
    assert out[0]["confidence"] == "Low"


def test_verdict_count_mismatch_is_an_error(monkeypatch):
    _model_returns(monkeypatch, [])
    with pytest.raises(ValueError):
        verifier.verify_claims([TRUE_CLAIM], "some context")


def test_prompt_forbids_supported_from_own_knowledge():
    prompt = verifier.load_prompt(verifier.PROMPT_PATH)
    assert "Base verdicts ONLY on the provided context" in prompt
    assert "Do NOT rely on your training data" in prompt

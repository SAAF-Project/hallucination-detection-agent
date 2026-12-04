"""Synthetic finding -> verification -> consumer contract, with no provider calls."""
import copy
from hashlib import sha256
import json
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest

from hallucination import annotator, claude_client, cli, extractor, verifier
from hallucination.aggregator import aggregate
from hallucination.finding_io import load_finding


@pytest.fixture
def finding():
    return {"id": "F-0099", "title": "Synthetic observation", "risk_rating": "Low",
            "observation": "Synthetic Article 99 requires imaginary controls.",
            "recommendation": "Review the source.", "metadata": {"synthetic": True}}


def fake_pipeline(monkeypatch, tmp_path, verdict="LIKELY_HALLUCINATED"):
    claim = {"claim": "Synthetic Article 99 requires imaginary controls.",
             "claim_type": "standard_reference", "verifiable": True}
    monkeypatch.setattr(extractor, "call_with_cached_system", lambda **kw: json.dumps([claim]))
    monkeypatch.setattr(verifier, "call_with_cached_system", lambda **kw: json.dumps([
        {"verdict": verdict, "confidence": "High", "reason": "Synthetic context has no Article 99."}]))
    monkeypatch.setattr(annotator, "retrieve_context", lambda *a, **kw: "Synthetic Article 1 is the only article.")
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(annotator, "LOG_PATH", log)
    return log


def test_high_exit_zero_is_completed_warning_not_consumer_clearance(monkeypatch, tmp_path, finding):
    log = fake_pipeline(monkeypatch, tmp_path)
    source, output = tmp_path / "finding.json", tmp_path / "annotated.json"
    source.write_text(json.dumps(finding))
    original_bytes = source.read_bytes()
    assert cli.main([str(source), "--output", str(output), "--quiet"]) == 0
    result = json.loads(output.read_text())
    assert source.read_bytes() == original_bytes
    assert {k: v for k, v in result.items() if k != "hallucination_check"} == finding
    check = result["hallucination_check"]
    assert (check["overall_risk"], check["warning"], check["blocked"]) == ("HIGH", True, False)
    assert len(check["verdicts"]) == check["claims_checked"] == 1
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(lines) == 1
    assert lines[0]["verdicts"] == check["verdicts"]
    assert lines[0]["model"] == check["model"]


def test_input_object_and_existing_annotation_are_preserved(monkeypatch, tmp_path, finding):
    fake_pipeline(monkeypatch, tmp_path)
    before = copy.deepcopy(finding)
    annotated = annotator.check_finding(finding)
    assert finding == before
    with pytest.raises(ValueError, match="already has a check"):
        annotator.check_finding(annotated)


def test_incomplete_verification_has_no_success_file_or_log(monkeypatch, tmp_path, finding):
    log = fake_pipeline(monkeypatch, tmp_path)
    monkeypatch.setattr(verifier, "call_with_cached_system", lambda **kw: "[]")
    source, output = tmp_path / "finding.json", tmp_path / "result.json"
    source.write_text(json.dumps(finding))
    assert cli.main([str(source), "--output", str(output)]) == 3
    assert not output.exists()
    assert not log.exists()


def test_existing_output_is_rejected_before_provider_work(monkeypatch, tmp_path, finding):
    source = tmp_path / "finding.json"
    source.write_text(json.dumps(finding))
    before = source.read_bytes()
    monkeypatch.setattr(cli, "check_finding", lambda *a: pytest.fail("must not run"))
    assert cli.main([str(source), "--output", str(source)]) == 1
    assert source.read_bytes() == before


def report_bundle(tmp_path, finding, case):
    source = json.dumps(finding).encode()
    finding_path = f"findings/{finding['id']}.json"
    entry = {
        "id": finding["id"], "path": finding_path, "finding_sha256": sha256(source).hexdigest(),
        "source_pointers": ["/gap_risk_summary/critical_gaps/0"], "evidence_references_status": "not_supplied",
    }
    if case == "older-manifest":
        entry.pop("finding_sha256")
    if case == "different-id":
        source = json.dumps({**finding, "id": "F-88"}).encode()
        entry["finding_sha256"] = sha256(source).hexdigest()
    manifest = json.dumps({
        "version": 1, "source_report_sha256": sha256(b"Synthetic saved report").hexdigest(),
        "findings": [entry], "review_status": "pending_human_review", "verification_status": "not_assessed",
    }).encode()
    archive_path = tmp_path / "handoff.zip"
    compression = ZIP_DEFLATED if case == "incompatible-compression" else ZIP_STORED
    with ZipFile(archive_path, "w", compression=compression) as archive:
        archive.writestr("provenance.json", manifest)
        archive.writestr(finding_path, source + b"\n" if case == "changed-finding" else source)
        if case == "unlisted-file":
            archive.writestr("notes.json", b"{}")
    return archive_path, manifest, entry


def test_report_handoff_cli_preserves_source_fields_and_records_selected_input(monkeypatch, tmp_path, finding):
    log = fake_pipeline(monkeypatch, tmp_path)
    archive, manifest, entry = report_bundle(tmp_path, finding, "valid")
    before = archive.read_bytes()
    digest = sha256(manifest).hexdigest()
    assert cli.main(["--report-handoff", str(archive), "--manifest-sha256", digest,
                     "--finding-id", finding["id"], "--quiet"]) == 0
    result = json.loads((tmp_path / f"{finding['id']}_checked.json").read_bytes())
    assert {key: value for key, value in result.items() if key != "hallucination_check"} == finding
    binding = result["hallucination_check"]["input_handoff"]
    assert binding["manifest_sha256"] == digest
    assert binding["finding_sha256"] == entry["finding_sha256"]
    assert binding["source_report_sha256"] == json.loads(manifest)["source_report_sha256"]
    assert binding["report_pointers"] == entry["source_pointers"]
    assert binding["producer_review_status"] == "pending_human_review"
    assert binding["producer_verification_status"] == "not_assessed"
    assert json.loads(log.read_bytes())["input_handoff"] == binding
    assert archive.read_bytes() == before


@pytest.mark.parametrize("case", [
    "changed-finding", "wrong-manifest", "different-id", "older-manifest", "unlisted-file",
    "incompatible-compression",
])
def test_report_handoff_refuses_unbound_input_before_model_or_output(monkeypatch, tmp_path, finding, case):
    monkeypatch.setattr(cli, "check_finding", lambda *a, **k: pytest.fail("unbound source reached verifier"))
    archive, manifest, _ = report_bundle(tmp_path, finding, case)
    digest = "0" * 64 if case == "wrong-manifest" else sha256(manifest).hexdigest()
    output = tmp_path / "annotated.json"
    assert cli.main(["--report-handoff", str(archive), "--manifest-sha256", digest,
                     "--finding-id", finding["id"], "--output", str(output)]) == 1
    assert not output.exists()


def test_repeated_claims_keep_positions(monkeypatch):
    claim = {"claim": "Repeated input", "claim_type": "other", "verifiable": True}
    monkeypatch.setattr(verifier, "call_with_cached_system", lambda **kw: json.dumps([
        {"claim": "Repeated input", "verdict": "SUPPORTED", "confidence": "High"},
        {"claim": "Repeated input", "verdict": "UNVERIFIED", "confidence": "Low"}]))
    result = verifier.verify_claims([claim, claim], "Synthetic source")
    assert [v["verdict"] for v in result] == ["SUPPORTED", "UNVERIFIED"]
    assert [v["claim"] for v in result] == ["Repeated input", "Repeated input"]


def test_reordered_model_claims_cannot_reassign_verdicts(monkeypatch):
    claims = [{"claim": name, "claim_type": "other", "verifiable": True} for name in ("A", "B")]
    monkeypatch.setattr(verifier, "call_with_cached_system", lambda **kw: json.dumps([
        {"claim": "B", "verdict": "SUPPORTED", "confidence": "High"},
        {"claim": "A", "verdict": "UNVERIFIED", "confidence": "Low"}]))
    with pytest.raises(ValueError, match="claim position"):
        verifier.verify_claims(claims, "Synthetic source")


@pytest.mark.parametrize("response", [
    SimpleNamespace(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text="[]")]),
    SimpleNamespace(stop_reason="end_turn", content=[]),
    SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="tool_use")]),
    SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=" ")]),
])
def test_incomplete_provider_response_is_rejected(monkeypatch, response):
    monkeypatch.setattr(claude_client, "_client", lambda: SimpleNamespace(
        messages=SimpleNamespace(create=lambda **kw: response)))
    with pytest.raises(ValueError):
        claude_client.call_with_cached_system(model="synthetic", system_prompt="", user_message="")


@pytest.mark.parametrize("response", ['[{"claim":"x"}]', '[{"claim":"x","verifiable":"false"}]',
                                      '[{"claim":"","verifiable":true}]', '[null]',
                                      '[{"claim":"x","verifiable":true,"verifiable":false}]'])
def test_malformed_extractor_result_is_not_no_claims(monkeypatch, response):
    monkeypatch.setattr(extractor, "call_with_cached_system", lambda **kw: response)
    with pytest.raises(ValueError):
        extractor.extract_claims("Synthetic input")


@pytest.mark.parametrize("raw", ['[]', '{"id": "F-01", "id": "F-02"}',
                                '{"id": NaN}', '{"id": 1e999}'])
def test_ambiguous_or_invalid_finding_is_rejected(tmp_path, raw):
    source = tmp_path / "finding.json"
    source.write_text(raw)
    with pytest.raises(ValueError):
        load_finding(source)


@pytest.mark.parametrize("verdict,confidence", [("UNVERIFIED", "Low"), ("LIKELY_HALLUCINATED", "Low")])
def test_low_summary_does_not_claim_unverified_or_uncertain_claim_is_supported(verdict, confidence):
    result = aggregate([{"claim": "x", "verdict": verdict, "confidence": confidence}])
    assert result["overall_risk"] == "LOW"  # Existing threshold is deliberately unchanged.
    assert "all 1 claims supported" not in result["summary"]
    assert "not a clearance" in result["summary"]

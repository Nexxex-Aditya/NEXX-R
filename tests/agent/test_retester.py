"""Retester role: returns a verdict for a finding (Phase 4)."""

from __future__ import annotations

from nexxr.agent import Retester
from nexxr.db.memory import InMemoryFindingRecorder
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


async def test_retester_returns_recorded_verdict() -> None:
    findings = InMemoryFindingRecorder()
    fid = await findings.add_finding({"summary": "Reflected XSS", "severity": "high", "dedup_key": "xss"})
    provider = FakeProvider([
        tool_response("record_verdict", {"verdict": "reproduced"}),
        text_response("confirmed"),
    ])
    verdict = await Retester(provider, findings).retest(finding_id=fid, conditions={})
    assert verdict == "reproduced"


async def test_retester_defaults_inconclusive_without_a_verdict() -> None:
    findings = InMemoryFindingRecorder()
    fid = await findings.add_finding({"summary": "x", "dedup_key": "x"})
    provider = FakeProvider([text_response("could not determine")])
    verdict = await Retester(provider, findings).retest(finding_id=fid, conditions={})
    assert verdict == "inconclusive"


async def test_retester_rejects_bad_verdict_value() -> None:
    findings = InMemoryFindingRecorder()
    fid = await findings.add_finding({"summary": "x", "dedup_key": "x"})
    provider = FakeProvider([
        tool_response("record_verdict", {"verdict": "totally-broken"}),  # invalid -> tool error
        text_response("giving up"),
    ])
    # the invalid verdict is rejected by the tool; the run ends inconclusive
    verdict = await Retester(provider, findings).retest(finding_id=fid, conditions={})
    assert verdict == "inconclusive"

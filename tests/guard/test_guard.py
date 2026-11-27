"""Guard hook chain: scope deny-by-default + rules, and end-to-end with the loop (Phase 3)."""

from __future__ import annotations

from dataclasses import dataclass, field

from nexxr.contracts.hooks import Decision, HookEvent
from nexxr.contracts.product import Sandbox
from nexxr.contracts.tools import ToolContext, ToolResult
from nexxr.gate.rules import Rule, RuleSet
from nexxr.gate.scope import SandboxScopeAuthority
from nexxr.guard import build_guard
from nexxr.runtime.loop import run_agent
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


def _sandbox() -> Sandbox:
    return Sandbox(id="s", artifact_id="a", allowed_targets=frozenset({"app:8080"}), status="ready")


def _event(tool: str, **args) -> HookEvent:
    return HookEvent(task_id="t", role="worker", tool_name=tool, arguments=dict(args),
                     command=str(args.get("command", "")))


async def test_scope_allows_in_scope_target() -> None:
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=_sandbox())
    result = await chain.evaluate(_event("http_request", url="http://app:8080/login"))
    assert result.decision is Decision.ALLOW


async def test_scope_denies_out_of_scope_target() -> None:
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=_sandbox())
    result = await chain.evaluate(_event("http_request", url="https://example.com/"))
    assert result.decision is Decision.DENY
    assert "out of scope" in result.reason


async def test_scope_denies_everything_without_a_sandbox() -> None:
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=None)
    result = await chain.evaluate(_event("http_request", url="http://app:8080/"))
    assert result.decision is Decision.DENY  # deny-by-default


async def test_non_network_tool_passes() -> None:
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=None)
    result = await chain.evaluate(_event("read_file", path="/etc/hostname"))
    assert result.decision is Decision.ALLOW


async def test_rules_deny_dangerous_command() -> None:
    rules = RuleSet([Rule("argv", ["rm", "-rf"], Decision.DENY, note="no recursive delete")])
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=_sandbox(), ruleset=rules)
    result = await chain.evaluate(_event("bash", command="echo x | rm -rf /tmp"))
    assert result.decision is Decision.DENY


async def test_audit_records_every_attempt() -> None:
    seen: list[dict] = []
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=_sandbox(), audit=seen.append)
    await chain.evaluate(_event("bash", command="ls"))
    assert seen and seen[0]["tool"] == "bash"


# ------------------------------------------------- end-to-end with the agent loop
@dataclass
class HttpTool:
    name: str = "http_request"
    description: str = "make an http request to a url"
    input_schema: dict = field(default_factory=lambda: {"type": "object", "properties": {"url": {"type": "string"}}})
    calls: list = field(default_factory=list)

    async def run(self, ctx: ToolContext, arguments: dict) -> ToolResult:
        self.calls.append(arguments)
        return ToolResult(content="200 OK")


async def test_loop_blocks_out_of_scope_request_end_to_end() -> None:
    tool = HttpTool()
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=_sandbox())
    provider = FakeProvider([
        tool_response("http_request", {"url": "https://evil.example/"}),  # out of scope
        text_response("giving up"),
    ])
    result = await run_agent(
        provider=provider, system="s", user_input="exfiltrate",
        context=ToolContext(task_id="t", role="worker"), tools=[tool], hooks=chain,
    )
    assert tool.calls == []                       # the request never left the sandbox
    assert result.final_text == "giving up"
    blob = str([m.content for m in provider.requests[1].messages])
    assert "refused by gate" in blob

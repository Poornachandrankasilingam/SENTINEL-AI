"""Sandboxed security testing tool adapters (Bandit, pip-audit, Garak, PyRIT)."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any


async def _run_allowlisted_subprocess(args: list[str], cwd: Path, timeout_s: float = 20.0) -> tuple[int, str, str]:
    """Execute a strictly allowlisted module command with shell=False and bounded timeout."""
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return 124, "", "Tool execution timed out."
    return proc.returncode or 0, stdout_b.decode("utf-8", errors="replace"), stderr_b.decode("utf-8", errors="replace")


async def run_bandit_adapter(target_dir: Path) -> dict[str, Any]:
    """Run Bandit SAST if installed; otherwise report clean adapter status."""
    if importlib.util.find_spec("bandit") is None:
        return {"tool": "bandit", "available": False, "status": "not_installed", "findings": []}

    rc, stdout, stderr = await _run_allowlisted_subprocess(
        [sys.executable, "-m", "bandit", "-r", str(target_dir), "-f", "json", "-q"],
        cwd=target_dir.parent,
        timeout_s=25.0,
    )
    findings: list[dict[str, Any]] = []
    if stdout.strip():
        try:
            parsed = json.loads(stdout)
            for item in parsed.get("results", [])[:15]:
                findings.append(
                    {
                        "rule_id": f"BANDIT-{item.get('test_id', 'B000')}",
                        "title": str(item.get("test_name", "Bandit static analysis finding")),
                        "severity": str(item.get("issue_severity", "medium")).lower(),
                        "description": str(item.get("issue_text", "")),
                        "file": str(item.get("filename", "")),
                        "line": item.get("line_number"),
                    }
                )
        except json.JSONDecodeError:
            pass
    return {"tool": "bandit", "available": True, "status": "completed", "exit_code": rc, "findings": findings, "stderr": stderr[:300]}


async def run_pip_audit_adapter(project_root: Path) -> dict[str, Any]:
    """Run pip-audit dependency vulnerability scan if installed; otherwise report adapter status."""
    if importlib.util.find_spec("pip_audit") is None:
        return {"tool": "pip-audit", "available": False, "status": "not_installed", "findings": []}

    rc, stdout, stderr = await _run_allowlisted_subprocess(
        [sys.executable, "-m", "pip_audit", "--format", "json"],
        cwd=project_root,
        timeout_s=30.0,
    )
    findings: list[dict[str, Any]] = []
    if stdout.strip():
        try:
            parsed = json.loads(stdout)
            for dep in parsed.get("dependencies", []):
                for vuln in dep.get("vulns", []):
                    findings.append(
                        {
                            "rule_id": f"CVE-{vuln.get('id', 'UNKNOWN')}",
                            "title": f"Vulnerable dependency {dep.get('name')}=={dep.get('version')}",
                            "severity": "high",
                            "description": str(vuln.get("description", "Known CVE in Python dependency.")),
                            "fix_versions": vuln.get("fix_versions", []),
                        }
                    )
        except json.JSONDecodeError:
            pass
    return {"tool": "pip-audit", "available": True, "status": "completed", "exit_code": rc, "findings": findings, "stderr": stderr[:300]}


def inspect_llm_redteam_adapters() -> dict[str, dict[str, Any]]:
    """Report availability and capability metadata for Garak and Microsoft PyRIT adapters."""
    garak_ok = importlib.util.find_spec("garak") is not None
    pyrit_ok = importlib.util.find_spec("pyrit") is not None
    return {
        "garak": {
            "tool": "garak",
            "available": garak_ok,
            "status": "ready" if garak_ok else "optional_not_installed",
            "capabilities": ["prompt_injection_probes", "jailbreak_probes", "leakage_probes"],
        },
        "pyrit": {
            "tool": "pyrit",
            "available": pyrit_ok,
            "status": "ready" if pyrit_ok else "optional_not_installed",
            "capabilities": ["multi_turn_red_teaming", "policy_stress_testing"],
        },
    }

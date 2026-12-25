#!/usr/bin/env python3
"""Выше порога ctxh отклоняет фоновую задачу ведущего, но не помощника (agent_id): контекст — ведущего.
Запуск: python3 tests/test_pretool.py — временные HOME и папка треда, bb подставной, живые треды не трогает."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

CTXH = str(Path(__file__).resolve().parent.parent / "ctxh")
bad = 0
with tempfile.TemporaryDirectory() as x:
    t, home, bb = Path(x) / "t", Path(x) / "h", Path(x) / "bb"
    t.mkdir(); home.mkdir()
    bb.write_text('#!/bin/sh\necho \'{"usage": {"usedTokens": 900000, "modelContextWindow": 1000000}}\'\n')
    bb.chmod(0o755)
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "BB_THREAD_ID": "thr_test", "BB_THREAD_STORAGE": str(t), "BB_CLI": str(bb)}
    for name, tool, bg, agent, deny in (
            ("ведущий, Bash фоном", "Bash", True, None, True), ("ведущий, Agent по умолчанию", "Agent", None, None, True),
            ("ведущий, Bash без фона", "Bash", None, None, False),
            ("помощник, Bash фоном", "Bash", True, "a1", False), ("помощник, Agent по умолчанию", "Agent", None, "a1", False)):
        inp = {"session_id": "s", "cwd": str(t), "tool_name": tool, "tool_input": {} if bg is None else {"run_in_background": bg}}
        if agent:
            inp["agent_id"] = agent
        r = subprocess.run([sys.executable, CTXH, "hook", "PreToolUse"], input=json.dumps(inp), capture_output=True, text=True, env=env)
        assert r.returncode == 0 and not r.stderr, r.stderr
        ok = ('"deny"' in r.stdout) == deny and (not agent or not r.stdout.strip())
        bad += not ok
        print("ок " if ok else "НЕТ", name)
sys.exit(1 if bad else 0)

#!/usr/bin/env python3
"""Стартовая вставка ctxh не длиннее предела Claude Code (10 000 знаков), и ничего не теряется.
Запуск: python3 tests/test_insert.py — временные HOME и папка треда, живые треды не трогает."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

CTXH = str(Path(__file__).resolve().parent.parent / "ctxh")
bad = 0


def run(event, t, home, **inp):
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "BB_THREAD_ID": "thr_test", "BB_THREAD_STORAGE": str(t), "BB_CLI": "/bin/false"}
    r = subprocess.run([sys.executable, CTXH, "hook", event], input=json.dumps({"session_id": "s", "cwd": str(t), **inp}),
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and not r.stderr, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""


def check(name, ok):
    global bad
    bad += not ok
    print("ок " if ok else "НЕТ", name)


def case(std, hand, prompt="[handoff] Контекст очищен. Продолжай по handoff.", cleared=True):
    with tempfile.TemporaryDirectory() as x:
        t, home = Path(x) / "t", Path(x) / "h"
        t.mkdir(); home.mkdir()
        rem = "\n## Напоминание\nНАПОМИНАНИЕ-ТРЕДА\n"
        (t / "STANDARD.md").write_text("ПРАВИЛА " + "п" * (std - 8 - len(rem)) + rem, encoding="utf-8")
        (t / "h.md").write_text("ЗАПИСКА " + "з" * (hand - 14) + " КОНЕЦ", encoding="utf-8")
        if cleared:
            (t / "op.json").write_text(json.dumps({"state": "CLEARED", "reason": "порог", "copy": str(t / "h.md")}), encoding="utf-8")
        a = run("SessionStart", t, home, source="startup")
        b = run("UserPromptSubmit", t, home, prompt=prompt)
        c = run("UserPromptSubmit", t, home, prompt="дальше")
        return a, b, c, json.loads((t / "op.json").read_text())


for std, hand in ((4995, 4500), (4995, 8990), (3000, 2000), (4995, 9500), (1000, 8900)):
    a, b, c, op = case(std, hand)
    n = f"правила {std}, записка {hand}"
    check(f"{n}: вставки {len(a)} и {len(b)} — в пределе", max(len(a), len(b)) <= 9900)
    check(f"{n}: правила при старте", "ПРАВИЛА" in a)
    whole = "ЗАПИСКА" in a + b and "КОНЕЦ" in a + b
    check(f"{n}: записка целиком либо ссылка", whole if hand <= 8000 else whole or "Первым действием прочитай" in a + b)
    check(f"{n}: записка один раз, дальше только напоминание", (a + b).count("ЗАПИСКА") <= 1 and c.strip().endswith("НАПОМИНАНИЕ-ТРЕДА") and "ЗАПИСКА" not in c and "pending" not in op)
a, b, c, op = case(4995, 4500, prompt="не сбрасывай")
check("«не сбрасывай» первым сообщением: записка не теряется", "КОНЕЦ" in b and "отложен до конца" in b)
a, b, c, op = case(4995, 4500, prompt="сбрасываемся")
check("«сбрасываемся» первым сообщением: просьба о записке пришла", "HANDOFF" in b and op["state"] == "REQUESTED")
a, b, c, op = case(4995, 4500, cleared=False)
check("новый тред без сброса: правила есть, записки нет", "ПРАВИЛА" in a and "ЗАПИСКА" not in a + b)
sys.exit(1 if bad else 0)

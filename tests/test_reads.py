#!/usr/bin/env python3
"""Разметка чтения в записке: большой файл без раздела возвращается один раз, размеченное проходит.
Запуск: python3 tests/test_reads.py — временные HOME и папка треда, живые треды не трогает."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

CTXH = str(Path(__file__).resolve().parent.parent / "ctxh")
# исполнителя очистки (фоновый процесс) не запускаем: проверяется только хук
RUN = "import runpy, subprocess, sys; P = subprocess.Popen; subprocess.Popen = type('P', (P,), {'__new__': lambda c, a, **k: None if 'worker' in a else object.__new__(c)}); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
bad = 0
HEAD = "Режим: continue\nПапка: {repo} · Ветка: main\n## Цель и рамки\nц\n## Состояние\nс\n## Дальнейшие действия\n1. д\n## Прочитать при старте\n"


def check(name, ok):
    global bad
    bad += not ok
    print("ок " if ok else "НЕТ", name)


def stop(read, checks=0):
    """→ (решение хука, состояние): Stop после записки с разделом чтения read."""
    with tempfile.TemporaryDirectory() as x:
        t, home, repo, cwd = (Path(x) / n for n in ("t", "h", "repo", "cwd"))
        for d in (t, home, repo, cwd):
            d.mkdir()
        for d, n in ((t, "big.md"), (repo, "code.py"), (cwd, "work.md"), (t, "STATE.md")):
            (d / n).write_text("б" * 7000, encoding="utf-8")
        (t / "small.md").write_text("м" * 5900, encoding="utf-8")     # байтов больше 6 000, знаков меньше
        (t / "op.json").write_text(json.dumps({"state": "REQUESTED", "reason": "порог", "req_time": time.time() - 60,
                                               "checks": checks, "tokens": 1, "pct": 1}), encoding="utf-8")
        (t / "HANDOFF.md").write_text(HEAD.format(repo=repo) + read + "\n", encoding="utf-8")
        fake = Path(x) / "bb"        # фоновых задач нет, тред не отвечает на clear
        fake.write_text('#!/bin/sh\ncase "$2" in show) echo \'{"thread":{"activeBackgroundAgentCount":0}}\';; '
                        'background-tasks) echo \'{"backgroundTasks":[]}\';; *) exit 1;; esac\n')
        fake.chmod(0o755)
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "BB_THREAD_ID": "thr_test", "BB_THREAD_STORAGE": str(t), "BB_CLI": str(fake)}
        r = subprocess.run([sys.executable, "-c", RUN, CTXH, "hook", "Stop"], input=json.dumps({"session_id": "s", "cwd": str(cwd), "stop_hook_active": True}),
                           capture_output=True, text=True, env=env)
        assert r.returncode == 0 and not r.stderr, r.stderr
        return r.stdout, (t / "ops.log").read_text(encoding="utf-8")


for read in ("1. `big.md` — к шагу 2, после запуска.", "2. К действию 1: `big.md` целиком; `small.md`.", "3. Для действия 1: `big.md`; для действия 2: `small.md`.",
             "1. code.py — код", "1. `work.md`"):
    out, log = stop(read)
    check(f"возвращено: {read}", "не сказано, что читать" in out and "FROZEN" not in log)
for read in ("1. `big.md`, «Итог» — к действию 1.", "1. Строки 1–4 `big.md` и первую строку `code.py`.", "1. В `big.md` — только места, названные в вопросах.",
             "1. `code.py:120–180`", "1. `big.md` целиком — инструкция, по ней идёт работа.", "1. `STATE.md` целиком; `small.md`.",
             "По надобности: `big.md` — при действии 4.", "Проверено и не менялось, заново не читать: `big.md`; `code.py`.",
             "Уже известно, не открывать: `big.md`.", "1. `нет-такого.md`", "Переписка: `python3 -I code.py` (find, show).",
             "1. `big.md` — к шагу 1, «Итог».", "1. Хвост code.py; big.md (с 13:45)."):
    out, log = stop(read)
    check(f"принято: {read}", not out and "FROZEN" in log)
out, log = stop("1. `big.md`", checks=1)
check("вторая попытка без разметки — принята, сброс не сорван", not out and "FROZEN" in log and "без разметки чтения" in log)
sys.exit(1 if bad else 0)

#!/usr/bin/env python3
"""Раскладка папки треда по MAP.md и размеры ядра (системы работы треда).

  python3 -I ~/.claude/handoff/kit/layout_check.py [--dir ПАПКА]   (по умолчанию $BB_THREAD_STORAGE)

ОТКАЗ (код 1): в корне файл или папка, которых нет в MAP.md (имя в обратных кавычках в строке списка); в STATE.md или
HANDOFF.md раздел с правилами — правила живут только в STANDARD.md; STANDARD.md > 5000 знаков или «Напоминание» > 600
(хук ctxh их тогда не вставит); STATE.md > 150 строк / 15000 знаков; HANDOFF.md > 12000 знаков. Код 0 — по карте.
"""
import argparse, os, re, sys

LIM = {"STANDARD": 5000, "REMIND": 600, "STATE": (150, 15000), "HANDOFF": 12000}
RULE_HEADS = {"STATE.md": ("рамки", "правила", "как писать", "договорённости"), "HANDOFF.md": ("правила",)}


def read(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=os.environ.get("BB_THREAD_STORAGE", "."))
    t = ap.parse_args().dir
    err = []
    mp = read(os.path.join(t, "MAP.md"))
    if mp is None:
        err.append("нет MAP.md — заведи по шаблону ~/.claude/handoff/kit/templates/MAP.md")
    else:
        names, item = set(), False
        for ln in mp.split("\n"):
            item = ln.startswith("- ") or (item and ln.startswith("  "))
            if item:
                names.update(x.rstrip("/") for x in re.findall(r"`([^`]+)`", ln))
        err += [f"мимо карты — {n}: положи в компонент по MAP.md или сначала добавь строку в карту"
                for n in sorted(os.listdir(t)) if n not in names and not n.startswith(".")]
    for f, words in RULE_HEADS.items():
        for n, ln in enumerate((read(os.path.join(t, f)) or "").split("\n"), 1):
            if ln.startswith("#") and any(w in ln.lower() for w in words):
                err.append(f"{f}, строка {n}: раздел с правилами вне STANDARD.md — {ln.strip()}")
    st = (read(os.path.join(t, "STANDARD.md")) or "").strip()
    if not st:
        err.append("нет STANDARD.md — заведи по шаблону ~/.claude/handoff/kit/templates/STANDARD.md")
    elif len(st) > LIM["STANDARD"]:
        err.append(f"STANDARD.md {len(st)} знаков > {LIM['STANDARD']}: хук не вставит его при старте")
    m = re.search(r"(?ms)^## Напоминание[^\n]*\n(.*?)(?=^## |\Z)", st)
    if st and not m:
        err.append("в STANDARD.md нет раздела «## Напоминание»")
    elif m and len(m.group(1).strip()) > LIM["REMIND"]:
        err.append(f"«Напоминание» {len(m.group(1).strip())} знаков > {LIM['REMIND']}")
    s = read(os.path.join(t, "STATE.md"))
    if s and (len(s.splitlines()) > LIM["STATE"][0] or len(s) > LIM["STATE"][1]):
        err.append(f"STATE.md {len(s.splitlines())} строк / {len(s)} знаков > {LIM['STATE'][0]} / {LIM['STATE'][1]}")
    h = read(os.path.join(t, "HANDOFF.md"))
    if h and len(h) > LIM["HANDOFF"]:
        err.append(f"HANDOFF.md {len(h)} знаков > {LIM['HANDOFF']}")
    for e in err:
        print("ОТКАЗ: " + e)
    print("раскладка: " + ("ОТКАЗ" if err else "по карте"))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())

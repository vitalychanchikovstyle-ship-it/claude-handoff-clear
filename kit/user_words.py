#!/usr/bin/env python3
"""Слова пользователя дословно — из полной записи разговора треда, с временем UTC.

Источники: архивы сессий, которые ctxh кладёт при каждом сбросе (<папка треда>/transcripts/*.jsonl[.zst]), и журнал
текущей сессии Claude Code. Глубина — вся история треда со включения ctxh (bb thread history отдаёт только 50 записей).
  python3 -I ~/.claude/handoff/kit/user_words.py                 # последние 20 сообщений пользователя
  python3 -I ~/.claude/handoff/kit/user_words.py --grep пауз --last 0   # все с подстрокой
  python3 -I ~/.claude/handoff/kit/user_words.py --journal --grep "…"  # строкой для DECISIONS.md
  python3 -I ~/.claude/handoff/kit/user_words.py --dump > words.txt     # все слова одним текстом (источник для precheck)
Служебное (хуки, handoff, сообщения других тредов, уведомления) скрыто; --all показывает с пометкой.
Папка треда — $BB_THREAD_STORAGE или --dir. Код выхода: 0 — найдено, 1 — ничего.
"""
import argparse, datetime, glob, json, os, subprocess, sys

SERVICE = ("[handoff]", "[bb message from", "<task-notification", "[лимиты", "[память треда", "[напоминание треда",
           "[правила треда", "Stop hook feedback", "<command-", "<local-command", "Caveat:", "[Request interrupted", "This session is being continued", "Please continue.")


def lines(path):
    if path.endswith(".zst"):
        out = subprocess.run(["zstd", "-dc", path], capture_output=True, timeout=120)
        return out.stdout.decode("utf-8", "replace").splitlines() if out.returncode == 0 else []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def sources(tdir):
    files = sorted(glob.glob(os.path.join(tdir, "transcripts", "*.jsonl*")))
    try:
        sid = json.load(open(os.path.join(tdir, "op.json"))).get("last_session", "")
    except Exception:
        sid = ""
    if sid:
        files += glob.glob(os.path.expanduser(f"~/.claude/projects/*/{sid}.jsonl"))
    return files


def messages(tdir):
    seen, out = set(), []
    for f in sources(tdir):
        for ln in lines(f):
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") == "queue-operation" and d.get("operation") == "enqueue":   # сообщение посреди хода
                d = {"type": "user", "uuid": "q" + d.get("timestamp", ""), "timestamp": d.get("timestamp", ""),
                     "message": {"content": d.get("content")}}
            if d.get("type") != "user" or d.get("uuid") in seen:
                continue
            c = (d.get("message") or {}).get("content")
            if isinstance(c, list):
                c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
            if not c or not c.strip():
                continue
            seen.add(d.get("uuid"))
            out.append((d.get("timestamp", ""), c.strip(), bool(d.get("isMeta") or d.get("isCompactSummary")) or c.lstrip().startswith(SERVICE)))
    res, last = [], {}
    for m in sorted(out):   # одно сообщение бывает записано дважды: в очереди посреди хода и потом обычным ходом
        t = datetime.datetime.fromisoformat(m[0].replace("Z", "+00:00")).timestamp() if m[0] else 0
        if m[1] in last and t - last[m[1]] < 2 * 3600:
            continue
        last[m[1]] = t
        res.append(m)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=os.environ.get("BB_THREAD_STORAGE", "."))
    ap.add_argument("--grep")
    ap.add_argument("--last", type=int, default=20, help="сколько последних показать (0 — все)")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--journal", action="store_true")
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args()
    ms = [m for m in messages(a.dir) if (a.all or not m[2]) and (not a.grep or a.grep.lower() in m[1].lower())]
    if a.last and not a.dump:
        ms = ms[-a.last:]
    for ts, text, svc in ms:
        when = ts[:19].replace("T", " ") + " UTC"
        if a.dump:
            print(text + "\n")
        elif a.journal:
            print(f"- Слова пользователя {when} (дословно, запись разговора): «{text}»")
        else:
            print(f"{when}{' · СЛУЖЕБНОЕ' if svc else ''}\n«{text}»\n")
    return 0 if ms else 1


if __name__ == "__main__":
    sys.exit(main())

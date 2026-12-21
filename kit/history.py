#!/usr/bin/env python3
"""Вся переписка треда: оглавление, поиск, показ куска. Архивы распаковываются в памяти, на диске остаются сжатыми.

Источники: архивы сессий, которые ctxh кладёт при каждом сбросе (<папка треда>/transcripts/*.jsonl.zst), и журнал
текущей сессии Claude Code.
  python3 -I ~/.claude/handoff/kit/history.py                     # оглавление: сессия, время, суть, первое сообщение
  python3 -I ~/.claude/handoff/kit/history.py find пауз           # где встречается (обе стороны; --who user|model)
  python3 -I ~/.claude/handoff/kit/history.py show 012 --at 14:05 # кусок сессии 012 с 14:05 (--n сообщений, по умолч. 20)
  python3 -I ~/.claude/handoff/kit/history.py show 012 --grep пауз # кусок вокруг первого совпадения
Папка треда — $BB_THREAD_STORAGE или --dir. Сессия — номер (012), «текущая» или имя файла. Код выхода: 0 — найдено, 1 — нет.
"""
import argparse, datetime, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from user_words import SERVICE, lines  # noqa: E402


def sessions(tdir):
    """[(метка, путь)] по порядку; дубли ручного режима (.snapshot, .bb-export) пропущены."""
    out = [(re.sub(r"\.jsonl(\.zst)?$", "", os.path.basename(f)), f)
           for f in sorted(glob.glob(os.path.join(tdir, "transcripts", "*.jsonl*")))
           if not re.search(r"\.(snapshot|bb-export)\.", f)]
    try:
        sid = json.load(open(os.path.join(tdir, "op.json"))).get("last_session", "")
    except Exception:
        sid = ""
    cur = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{sid}.jsonl")) if sid else []
    return out + [("текущая", cur[0])] if cur else out


def text_of(c):
    if isinstance(c, str):
        return c, []
    txt, tools = [], []
    for x in c or []:
        if not isinstance(x, dict):
            continue
        if x.get("type") == "text":
            txt.append(x.get("text", ""))
        elif x.get("type") == "tool_use":
            i = x.get("input") or {}
            arg = i.get("command") or i.get("file_path") or i.get("description") or i.get("prompt") or ""
            tools.append(f"{x.get('name')}: {str(arg).splitlines()[0][:160] if arg else ''}")
    return "\n".join(txt), tools


def messages(path):
    """[(время, кто, текст, служебное)] — реплики пользователя и модели; вызовы программ — строкой «→ …»."""
    out, seen = [], set()
    for ln in lines(path):
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if d.get("type") == "queue-operation" and d.get("operation") == "enqueue":
            d = {"type": "user", "uuid": "q" + d.get("timestamp", ""), "timestamp": d.get("timestamp", ""),
                 "message": {"content": d.get("content")}}
        t = d.get("type")
        if t not in ("user", "assistant") or d.get("uuid") in seen:
            continue
        seen.add(d.get("uuid"))
        txt, tools = text_of((d.get("message") or {}).get("content"))
        txt = txt.strip()
        if t == "user":
            if txt:
                out.append((d.get("timestamp", ""), "user", txt, bool(d.get("isMeta") or d.get("isCompactSummary"))
                            or txt.lstrip().startswith(SERVICE)))
        else:
            if txt:
                out.append((d.get("timestamp", ""), "model", txt, False))
            out += [(d.get("timestamp", ""), "tool", "→ " + s, False) for s in tools]
    res, last = [], {}
    for m in out:   # сообщение посреди хода записано дважды: в очереди и потом обычным ходом (в пределах 2 ч)
        t = sec(m[0])
        if m[1] == "user" and m[2] in last and t - last[m[2]] < 7200:
            continue
        if m[1] == "user":
            last[m[2]] = t
        res.append(m)
    return res


def gist(tdir, label):
    """Строка «Суть:» из handoff этой сессии (handoff-archive/<дата>_session-NNN.md), если есть."""
    m, why = re.search(r"session-(\d+)", label), ""
    for f in glob.glob(os.path.join(tdir, "handoff-archive", f"*session-{m.group(1)}*.md")) if m else []:
        for ln in open(f, encoding="utf-8", errors="replace"):
            if ln.startswith("Суть:"):
                return ln[5:].strip()
            if "Причина:" in ln and not why:
                why = "причина сброса — " + ln.split("Причина:", 1)[1].split("·")[0].strip()
        return why
    return ""


def sec(ts):
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0


def hhmm(ts):
    return ts[:16].replace("T", " ")


def pick(ss, key):
    if key in ("текущая", "current"):
        key = "текущая"
    hits = [s for s in ss if s[0] == key or s[0].endswith("session-" + key.zfill(3)) or os.path.basename(s[1]) == key]
    return hits[-1] if hits else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="index", choices=["index", "find", "show"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--dir", default=os.environ.get("BB_THREAD_STORAGE", "."))
    ap.add_argument("--who", choices=["user", "model", "all"], default="all")
    ap.add_argument("--max", type=int, default=40, help="find: сколько совпадений показать")
    ap.add_argument("--at", help="show: с какого времени, ЧЧ:ММ")
    ap.add_argument("--grep", help="show: начать у первого совпадения")
    ap.add_argument("--n", type=int, default=20, help="show: сколько реплик")
    ap.add_argument("--all", action="store_true", help="показывать служебные сообщения (хуки, handoff)")
    a = ap.parse_args()
    ss = sessions(a.dir)
    if not ss:
        print(f"нет архивов в {a.dir}/transcripts")
        return 1

    if a.cmd == "index":
        for label, f in ss:
            ms = messages(f)
            us = [m for m in ms if m[1] == "user" and not m[3]]
            md = [m for m in ms if m[1] == "model"]
            first = f"«{us[0][2]}»" if us else f"модель: {md[0][2]}" if md else ""
            e = hhmm(ms[-1][0]) if ms else ""
            span = f"{hhmm(ms[0][0])} — {e[11:] if e[:10] == ms[0][0][:10] else e}" if ms else "пусто"
            g = gist(a.dir, label)
            print(f"{label} · {span} · реплик пользователя {len(us)}\n  "
                  + (f"суть: {g}\n  " if g else "") + f"начало: {first.replace(chr(10), ' ')[:110]}")
        return 0

    if not a.arg and not (a.cmd == "show" and (a.at or a.grep)):
        ap.error("нужен аргумент: find ТЕКСТ / show СЕССИЯ")

    if a.cmd == "find":
        n, q = 0, a.arg.lower()
        for label, f in ss:
            for ts, who, txt, svc in messages(f):
                if (svc and not a.all) or (a.who != "all" and who != a.who):
                    continue
                i = txt.lower().find(q)
                if i < 0:
                    continue
                n += 1
                if n <= a.max:
                    snip = txt[max(0, i - 150):i + 250].replace("\n", " ")
                    print(f"{label} · {hhmm(ts)} · {who}\n  …{snip}…")
        if n > a.max:
            print(f"… ещё {n - a.max}; уточни запрос или --max")
        return 0 if n else 1

    s = pick(ss, a.arg or "текущая")
    if not s:
        print(f"нет сессии {a.arg}; список — history.py index")
        return 1
    ms = [m for m in messages(s[1]) if a.all or not m[3]]
    start = 0
    if a.at:
        start = next((i for i, m in enumerate(ms) if m[0][11:16] >= a.at), len(ms))
    if a.grep:
        start = next((i for i, m in enumerate(ms) if i >= start and a.grep.lower() in m[2].lower()), None)
        if start is None:
            print("не найдено")
            return 1
        start = max(0, start - 2)
    part = ms[start:start + a.n]
    for ts, who, txt, svc in part:
        print(f"[{hhmm(ts)} {who}{' · служебное' if svc else ''}] {txt}\n" if who != "tool" else f"  {txt}")
    if start + a.n < len(ms):
        print(f"… дальше: show {a.arg or 'текущая'} --at {ms[start + a.n][0][11:16]}")
    return 0 if part else 1


if __name__ == "__main__":
    sys.exit(main())

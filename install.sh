#!/usr/bin/env bash
# Установка для текущего пользователя: ctxh + правила в ~/.claude/handoff, хуки в ~/.claude/settings.json.
# Повторный запуск безопасен: файлы обновляются, хуки не задваиваются. Копия настроек — settings.json.bak-ctxh-<время>.
# Запуск из клона:  bash install.sh
# Без клона:        curl -fsSL https://raw.githubusercontent.com/vitalychanchikovstyle-ship-it/claude-handoff-clear/main/install.sh | bash
set -euo pipefail
RAW="https://raw.githubusercontent.com/vitalychanchikovstyle-ship-it/claude-handoff-clear/main"
DST="$HOME/.claude/handoff"
mkdir -p "$DST"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
for f in ctxh ctxl ctxc handoff-rules.md; do
  if [ -n "$SRC" ] && [ -f "$SRC/$f" ]; then cp "$SRC/$f" "$DST/$f.new"
  else curl -fsSL "$RAW/$f" -o "$DST/$f.new"; fi
  mv -f "$DST/$f.new" "$DST/$f"
done
chmod 700 "$DST/ctxh" "$DST/ctxl" "$DST/ctxc"
python3 -m py_compile "$DST/ctxh" "$DST/ctxl" "$DST/ctxc" && rm -rf "$DST/__pycache__"
python3 - "$HOME/.claude/settings.json" <<'EOF'
import json, os, sys, time, shutil
p = sys.argv[1]
d = {}
if os.path.exists(p):
    shutil.copy2(p, p + ".bak-ctxh-" + time.strftime("%Y%m%d-%H%M%S"))
    with open(p) as f:
        d = json.load(f)
hooks = d.setdefault("hooks", {})
for ev in ("SessionStart", "UserPromptSubmit", "Stop", "PreCompact", "PreToolUse"):
    cmd = f"python3 ~/.claude/handoff/ctxh hook {ev}"
    lst = hooks.setdefault(ev, [])
    if any("ctxh hook " + ev in h.get("command", "") for g in lst for h in g.get("hooks", [])):
        continue
    g = {"hooks": [{"type": "command", "command": cmd, "timeout": 60}]}
    if ev == "PreToolUse":
        g = {"matcher": "Agent|Task|Bash", **g}
    lst.append(g)
# ctxl — контроль лимитов подписки
for ev, matcher in (("UserPromptSubmit", None), ("PostToolUse", None), ("PreToolUse", "Agent|Task"), ("Stop", None)):
    cmd = f"python3 ~/.claude/handoff/ctxl hook {ev}"
    lst = hooks.setdefault(ev, [])
    if any("ctxl hook " + ev in h.get("command", "") for g in lst for h in g.get("hooks", [])):
        continue
    g = {"hooks": [{"type": "command", "command": cmd, "timeout": 60}]}
    if matcher:
        g = {"matcher": matcher, **g}
    lst.append(g)
# автокомпакт — только страховка у края окна 1M (по умолчанию «auto» ≈ 400 тыс. для 1M-моделей); сброс делает ctxh
d.setdefault("autoCompactWindow", 1000000)
tmp = p + ".tmp"
with open(tmp, "w") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
os.replace(tmp, p)
print("ctxh и ctxl установлены:", os.path.expanduser("~/.claude/handoff"), "; хуки в", p)
EOF
command -v zstd >/dev/null || echo "Внимание: нет zstd — архив журнала не будет создаваться (sudo apt install zstd)"

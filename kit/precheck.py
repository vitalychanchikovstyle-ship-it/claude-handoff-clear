#!/usr/bin/env python3
"""Проверка документа перед отправкой (второй модели или пользователю) — правила письма STANDARD.md.

  python3 -I ~/.claude/handoff/kit/precheck.py ДОКУМЕНТ [--src ФАЙЛ ...] [--max ЗНАКОВ] [--full]

А. Цитаты в «ёлочках» от 25 знаков ищутся дословно (пробелы сведены, ё=е) в словах пользователя из полной записи
   разговора (kit/user_words.py), в DECISIONS.md папки треда и в файлах --src. Не найдена — ОШИБКА.
Б. Одно число в разных местах: у одних и тех же двух слов после числа разные числа — список для просмотра.
В. Слова-усилители («все», «всегда», «исключает», «проверено»…) в строках без ссылки на источник — список для просмотра.
--max: предел размера документа (записка пользователю — 5000). Папка треда — $BB_THREAD_STORAGE или --dir.
Код выхода: 0 — ошибок А нет и размер в пределе; 1 — есть; 2 — источники не прочитаны.
"""
import argparse, collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_words  # noqa: E402

AMP = re.compile(r"(?<![а-яёА-ЯЁ])(все|всех|всем|всеми|всё|каждый|каждая|каждое|каждого|каждой|каждую|всегда|никогда|нигде|"
                 r"везде|всюду|любой|любая|любое|любого|исключает|исключают|исключено|полностью|целиком|гарантирует|"
                 r"гарантировано|проверено|прочитано|ни один|ни одна|ни одного|ни одной)(?![а-яёА-ЯЁ])", re.I)
REF = re.compile(r"`[^`]+`|\d+\s+из\s+\d+|строк[аиу]?\s+\d+")
QUOTE = re.compile(r"«([^«»]{25,})»")
NUM = re.compile(r"(?<![\w.,:/-])(\d{1,6})\s+([а-яёА-ЯЁ]{4,})(?:\s+([а-яёА-ЯЁ]{4,}))?")


def norm(s):
    return re.sub(r"\s+", " ", s.replace("ё", "е").replace("Ё", "Е")).strip().lower()


def stem(w):
    w = w.lower().replace("ё", "е")
    return w[:max(4, len(w) - 3)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doc")
    ap.add_argument("--src", nargs="*", default=[])
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--dir", default=os.environ.get("BB_THREAD_STORAGE", "."))
    a = ap.parse_args()
    text = open(a.doc, encoding="utf-8").read()
    lines, cap = text.split("\n"), None if a.full else 40
    over = a.max and len(text) > a.max
    if over:
        print(f"ОТКАЗ: документ {len(text)} знаков, предел {a.max}")
    corpus, names = [], []
    try:
        w = [t for _, t, svc in user_words.messages(a.dir) if not svc]
        corpus.append(norm("\n".join(w)))
        names.append(f"слова пользователя ({len(w)} сообщений)")
        for p in [os.path.join(a.dir, "DECISIONS.md")] + a.src:
            if os.path.exists(p) and os.path.abspath(p) != os.path.abspath(a.doc):
                corpus.append(norm(open(p, encoding="utf-8").read()))
                names.append(os.path.basename(p))
    except Exception as e:
        print(f"источники не прочитаны: {e}", file=sys.stderr)
        return 2
    print("Источники цитат: " + "; ".join(names))
    bad, total = [], 0
    for n, ln in enumerate(lines, 1):
        for q in QUOTE.findall(ln):
            pieces = [x.strip(" .,;:!?—-") for x in re.split(r"\s*(?:…|\.\.\.|\[…\]|\[\.\.\.\])\s*", norm(q))]
            pieces = [x for x in pieces if len(x) >= 15]
            if pieces:
                total += 1
                miss = [x for x in pieces if not any(x in c for c in corpus)]
                if miss:
                    bad.append((n, miss[0]))
    print(f"\nА. Цитаты от 25 знаков: {total}; не найдены дословно: {len(bad)}")
    for n, q in bad[:cap]:
        print(f"  строка {n}: «{q[:150]}»")
    seen = collections.defaultdict(lambda: collections.defaultdict(list))
    for n, ln in enumerate(lines, 1):
        for num, w1, w2 in NUM.findall(ln):
            if w2:
                seen[stem(w1) + " " + stem(w2)][num].append(n)
    div = sorted(((k, v) for k, v in seen.items() if len(v) > 1), key=lambda kv: -sum(map(len, kv[1].values())))
    print(f"\nБ. Слова с разными числами: {len(div)} (расхождение или разные вещи — решает автор)")
    for k, v in div[:cap]:
        print(f"  «{k}…»: " + "; ".join(f"{num} — строки {','.join(map(str, ls[:6]))}" for num, ls in sorted(v.items())))
    amp = [(n, m.group(0)) for n, ln in enumerate(lines, 1) for m in [AMP.search(ln)] if m and not REF.search(ln)]
    print(f"\nВ. Слова-усилители без ссылки на источник: {len(amp)} из {len(lines)} строк")
    for n, w in amp[:cap]:
        print(f"  строка {n}: «{w}» — {lines[n - 1].strip()[:110]}")
    print("\nИтог: " + ("ОШИБКИ — править до отправки" if bad or over else "ошибок нет; Б и В просмотреть"))
    return 1 if bad or over else 0


if __name__ == "__main__":
    sys.exit(main())

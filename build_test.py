#!/usr/bin/env python3
"""Playlist di prova: per ogni dispositivo solo i canali aggiunti o modificati dalle PR aperte. La lancia test.yml.

Uso:   python3 build_test.py STABILE OUT [NUMERO:PRIMA:DOPO ...]   # cartelle con le playlist generate
       python3 build_test.py --selftest
"""
import os
import re
import sys

from build import OUTPUTS


def entries(text):
    """Coppie (#EXTINF, url), nel formato scritto da build.py."""
    lines = text.splitlines()
    return [(a, b) for a, b in zip(lines, lines[1:]) if a.startswith("#EXTINF")]


def retitle(entry, title):
    """Gruppo TEST e niente numero: la playlist sta accanto a quella stabile sulla stessa TV."""
    info = re.sub(r' tvg-chno="[^"]*"', "", entry[0])
    info = re.sub(r'group-title="[^"]*"', 'group-title="TEST"', info)
    head, sep, name = info.rpartition('",')
    return f"{head}{sep}{title(name)}\n{entry[1]}\n"


def render_test(stable, prs):
    out = [retitle(e, lambda name, n=n: f"{name} - PR {n}")
           for n, old, new in prs for e in entries(new) if e not in set(entries(old))]
    # mai vuota: un player puo' rifiutare una playlist senza canali
    out = out or [retitle(entries(stable)[0], lambda name: "Nessuna modifica da provare")]
    return stable.splitlines()[0] + "\n" + "".join(out)


def _selftest():
    e = lambda name, url: f'#EXTINF:-1 tvg-id="{name}" tvg-chno="4" group-title="Rai",{name}\n{url}\n'
    old = '#EXTM3U x-tvg-url="g"\n' + e("A", "u1") + e("B", "u2")
    new = '#EXTM3U x-tvg-url="g"\n' + e("A", "u1") + e("B", "u3") + e("C, D", "u4")
    assert render_test(old, [("7", old, new)]) == (
        '#EXTM3U x-tvg-url="g"\n#EXTINF:-1 tvg-id="B" group-title="TEST",B - PR 7\nu3\n'
        '#EXTINF:-1 tvg-id="C, D" group-title="TEST",C, D - PR 7\nu4\n')
    for prs in ([], [("7", old, old)]):
        assert entries(render_test(old, prs)) == [
            ('#EXTINF:-1 tvg-id="A" group-title="TEST",Nessuna modifica da provare', "u1")]


def read(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:  # playlist che in quella PR non esiste
        return ""


def main():
    if sys.argv[1:] == ["--selftest"]:
        return _selftest()
    stable, out, prs = sys.argv[1], sys.argv[2], [a.split(":") for a in sys.argv[3:]]
    os.makedirs(out, exist_ok=True)
    for name in OUTPUTS:
        text = render_test(read(stable, name), [(n, read(old, name), read(new, name)) for n, old, new in prs])
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


if __name__ == "__main__":
    main()

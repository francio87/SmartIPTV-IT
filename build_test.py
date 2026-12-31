#!/usr/bin/env python3
"""Playlist di prova: in cima tutti gli stream dei canali toccati dalle PR aperte, sotto la playlist di debug.
La lancia test.yml.

Uso:   python3 build_test.py STABILE OUT [NUMERO:PRIMA:DOPO ...]   # cartelle con le playlist generate
       python3 build_test.py --selftest
"""
import os
import re
import sys

from build import DEBUG, OUTPUTS

TEST = "iptv-it-test.m3u"


def channels(text):
    """tvg-id -> voci (#EXTINF, url), nel formato scritto da build.py."""
    out, lines = {}, text.splitlines()
    for a, b in zip(lines, lines[1:]):
        if a.startswith("#EXTINF"):
            out.setdefault(re.search(r'tvg-id="([^"]*)"', a)[1], []).append((a, b))
    return out


def streams(entries):
    """Url e user-agent: il nome di debug contiene le misure, che cambiano a ogni check.py --update."""
    return {(url, "".join(re.findall(r' user-agent="[^"]*"', info))) for info, url in entries}


def touched(old, new):
    """Voci di debug dei canali con stream nuovi, o con una scelta diversa su almeno un dispositivo.
    Uno stream solo tolto non conta: non c'e' niente da provare."""
    o, n = ({f: channels(t) for f, t in x.items()} for x in (old, new))
    return [e for c, es in n[DEBUG].items()
            if streams(es) - streams(o[DEBUG].get(c, []))
            or any(n[f].get(c) != o[f].get(c) for f in OUTPUTS) for e in es]


def separator(text):
    # voce fittizia: l'indirizzo non risponde, serve solo il nome
    return f'#EXTINF:-1 group-title="TEST",---------- {text} ----------\nhttp://127.0.0.1/separatore.m3u8\n'


def render_test(debug, prs):
    top = ""
    for n, old, new in prs:
        for info, url in touched(old, new):
            head, sep, name = re.sub(r'group-title="[^"]*"', 'group-title="TEST"', info).rpartition('",')
            top += f"{head}{sep}PR{n} {name}\n{url}\n"
    head, _, rest = debug.partition("\n")
    return (f"{head}\n" + separator("DA PROVARE" if top else "NESSUNA PR DA PROVARE") + top
            + separator("TUTTI GLI STREAM") + rest)


def _selftest():
    e = lambda c, name, url: f'#EXTINF:-1 tvg-id="{c}" group-title="Rai",{name}\n{url}\n'
    def tree(debug, pick):
        return {DEBUG: "#EXTM3U\n" + debug, **{f: "#EXTM3U\n" + pick for f in OUTPUTS}}
    a, b = e("a", "001 A HLS 720p", "u1"), e("b", "002 B HLS", "u2") + e("b", "003 B DASH", "u3")
    old = tree(a + b, e("a", "A", "u1") + e("b", "B", "u2"))
    names = lambda *prs: [l.rpartition('",')[2] for l in render_test(old[DEBUG], prs).splitlines() if l.startswith("#EXTINF")]
    base = ["---------- TUTTI GLI STREAM ----------", "001 A HLS 720p", "002 B HLS", "003 B DASH"]
    none, some = ["---------- NESSUNA PR DA PROVARE ----------"], ["---------- DA PROVARE ----------"]
    assert names() == names(("7", old, old)) == none + base
    # solo misure diverse: niente da provare
    assert names(("7", old, tree(a.replace("720", "1080") + b, e("a", "A", "u1") + e("b", "B", "u2")))) == none + base
    # una riserva tolta: niente da provare
    assert names(("7", old, tree(a + e("b", "002 B HLS", "u2"), old["iptv-it-hls.m3u"][8:]))) == none + base
    # stessi stream, scelta diversa: tutti gli stream del canale; piu' un canale nuovo in un'altra PR
    swap = tree(a + b, e("a", "A", "u1") + e("b", "B", "u3"))
    add = tree(a + b + e("c", "004 C, D HLS", "u4"), old["iptv-it-hls.m3u"][8:] + e("c", "C, D", "u4"))
    assert names(("7", old, swap), ("8", old, add)) == some + ["PR7 002 B HLS", "PR7 003 B DASH", "PR8 004 C, D HLS"] + base


def load(folder):
    out = {}
    for name in (DEBUG, *OUTPUTS):
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                out[name] = f.read()
        except FileNotFoundError:  # playlist che in quella PR non esiste
            out[name] = ""
    return out


def main():
    if sys.argv[1:] == ["--selftest"]:
        return _selftest()
    stable, out, prs = sys.argv[1], sys.argv[2], [a.split(":") for a in sys.argv[3:]]
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, TEST), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_test(load(stable)[DEBUG], [(n, load(old), load(new)) for n, old, new in prs]))


if __name__ == "__main__":
    main()

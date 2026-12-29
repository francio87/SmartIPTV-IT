#!/usr/bin/env python3
"""Genera le playlist da channels.csv (canali) e streams.csv (stream di ogni canale). Solo stdlib Python 3.8+.

Uso:   python3 build.py           # scrive le playlist
       python3 build.py --check   # selftest + exit 1 se le playlist nel repo non corrispondono ai csv (CI)

channels.csv: lcn, tvg-id, name, group, logo, marchio, fonte
streams.csv:  piu' righe per canale, in ordine di preferenza
  a mano:     tvg-id, url, user-agent, non-va-su (dispositivi su cui e' stato provato e non va: samsung, firetv), note
  misurate:   stato, tipo, altezza, kbps, cifratura, ua-ko (le scrive `python3 check.py --update`)
Per ogni dispositivo si usa il primo stream vivo e compatibile.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUTS = {"iptv-it-hls.m3u": "hls", "iptv-it-dash-variant.m3u": "samsung", "iptv-it-firetv.m3u": "firetv",
           "iptv-it.m3u": "hls"}  # ponytail: vecchio URL, togliere a fine transizione
TEST = "iptv-it-test.m3u"  # tutti gli stream, da provare sulla TV


def pick(streams, device):
    """Primo stream vivo e compatibile; altrimenti il primo vivo, poi il primo: un canale non sparisce mai."""
    live = [s for s in streams if s["stato"] != "ko"]
    fit = [s for s in live if device not in s["non-va-su"].split()
           and not (device == "hls" and s["tipo"] == "dash")]  # "hls" = player che non leggono il DASH
    return (fit or live or streams)[0]


def entry(r, s, name, lcn=True):
    chno = f' tvg-chno="{r["lcn"]}"' if lcn else ""
    ua = f' user-agent="{s["user-agent"]}"' if s["user-agent"] else ""
    return (f'#EXTINF:-1 tvg-id="{r["tvg-id"]}"{chno} tvg-logo="{r["logo"]}" tvg-country="IT" '
            f'tvg-language="Italiano" group-title="{r["group"]}"{ua},{name}\n{s["url"]}\n')


def render(rows, streams, device):
    return "#EXTM3U\n" + "".join(entry(r, pick(streams[r["tvg-id"]], device), r["name"]) for r in rows)


def render_test(rows, streams):
    """Una voce numerata per stream; dove il server filtra lo user-agent (ua-ko) anche una per user-agent.
    UA-TV = nessun attributo: il dispositivo manda il proprio."""
    out, n = "#EXTM3U\n", 0
    for r in rows:
        for s in streams[r["tvg-id"]]:
            if s["stato"] == "ko":
                continue
            for ua in sorted({s["user-agent"]} | ({"", "HbbTV/1.6.1"} if s["ua-ko"] else set())):
                n += 1
                res = f"{s['altezza']}p" if s["altezza"] not in ("", "0") else "?p"
                name = (f"{n:03d} {r['name']} {s['tipo'].upper()} {res}{' AES' if s['cifratura'] else ''}"
                        f" UA-{ua.split('/')[0] or 'TV'}")
                out += entry(r, {**s, "user-agent": ua}, name, lcn=False)
    return out


def _selftest():
    s = lambda u, **k: dict({"url": u, "stato": "ok", "tipo": "hls", "cifratura": "", "non-va-su": ""}, **k)
    ss = [s("ko", stato="ko"), s("no", **{"non-va-su": "samsung"}), s("ok")]
    assert pick(ss, "firetv")["url"] == "no" and pick(ss, "samsung")["url"] == "ok"
    assert pick([s("d", tipo="dash"), s("h")], "hls")["url"] == "h"
    t = render_test([{"lcn": "1", "tvg-id": "a", "name": "A", "logo": "", "group": "G"}], {"a": [
        s("u1", altezza="720", **{"user-agent": "", "ua-ko": "vlc"}), s("u2", stato="ko"),
        s("u3", tipo="dash", altezza="900", **{"user-agent": "", "ua-ko": ""})]})
    assert [l.split(",")[-1] for l in t.splitlines() if l.startswith("#EXTINF")] == [
        "001 A HLS 720p UA-TV", "002 A HLS 720p UA-HbbTV", "003 A DASH 900p UA-TV"], t
    assert pick(ss[:2], "samsung")["url"] == "no" and pick(ss[:1], "samsung")["url"] == "ko"


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    rows, streams = load("channels.csv"), {}
    for s in load("streams.csv"):  # input al confine: niente righe che rompono #EXTINF
        if not s["url"].startswith(("http://", "https://")) or '"' in s["user-agent"]:
            sys.exit(f"streams.csv: riga non valida: {s}")
        streams.setdefault(s["tvg-id"], []).append(s)
    for r in rows:
        if not (r["lcn"].isdigit() and r["tvg-id"] and r["name"]):
            sys.exit(f"channels.csv: riga non valida: {r}")
        if any('"' in r[k] for k in ("tvg-id", "name", "group", "logo")):
            sys.exit(f"channels.csv: virgolette non ammesse: {r['name']}")
        if r["tvg-id"] not in streams:
            sys.exit(f"streams.csv: nessuno stream per {r['tvg-id']}")
    rows.sort(key=lambda r: int(r["lcn"]))
    texts = {name: render(rows, streams, device) for name, device in OUTPUTS.items()}
    texts[TEST] = render_test(rows, streams)
    if "--check" in sys.argv:
        _selftest()
    stale = []
    for name, text in texts.items():
        path = os.path.join(HERE, name)
        if "--check" in sys.argv:
            try:
                with open(path, encoding="utf-8") as f:
                    same = f.read() == text
            except OSError:
                same = False
            if not same:
                stale.append(name)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    if stale:
        sys.exit(f"{', '.join(stale)} non allineati ai csv: eseguire python3 build.py")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Genera le playlist da channels.csv (unica sorgente). Solo stdlib Python 3.8+.

Uso:   python3 build.py           # scrive le playlist
       python3 build.py --check   # exit 1 se le playlist nel repo non corrispondono a channels.csv (CI)

channels.csv: lcn, tvg-id, name, group, logo, user-agent, hls, dash, marchio, fonte
  - iptv-it-hls.m3u           usa sempre `hls`
  - iptv-it-dash-variant.m3u  usa `dash` quando presente (dispositivi che non riproducono HLS cifrato AES-128), altrimenti `hls`
  - iptv-it.m3u               copia di iptv-it-hls.m3u per i vecchi URL (transizione)
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUTS = {"iptv-it-hls.m3u": False, "iptv-it-dash-variant.m3u": True,  # file -> preferisci DASH
           "iptv-it.m3u": False}  # ponytail: vecchio URL, togliere a fine transizione


def render(rows, prefer_dash):
    out = ["#EXTM3U"]
    for r in sorted(rows, key=lambda r: int(r["lcn"])):
        dash = prefer_dash and r["dash"]
        ua = "" if dash or not r["user-agent"] else f' user-agent="{r["user-agent"]}"'
        out.append(f'#EXTINF:-1 tvg-id="{r["tvg-id"]}" tvg-chno="{r["lcn"]}" tvg-logo="{r["logo"]}" tvg-country="IT" '
                   f'tvg-language="Italiano" group-title="{r["group"]}"{ua},{r["name"]}')
        out.append(r["dash"] if dash else r["hls"])
    return "\n".join(out) + "\n"


def main():
    with open(os.path.join(HERE, "channels.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:  # input al confine: niente righe incomplete o con virgolette che rompono #EXTINF
        if not (r["lcn"].isdigit() and r["tvg-id"] and r["name"] and r["hls"].startswith(("http://", "https://"))):
            sys.exit(f"channels.csv: riga non valida: {r}")
        if any('"' in r[k] for k in ("tvg-id", "name", "group", "logo", "user-agent")):
            sys.exit(f"channels.csv: virgolette non ammesse: {r['name']}")
    stale = []
    for name, prefer_dash in OUTPUTS.items():
        path, text = os.path.join(HERE, name), render(rows, prefer_dash)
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
        sys.exit(f"{', '.join(stale)} non allineati a channels.csv: eseguire python3 build.py")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Genera le playlist da channels.csv (canali), streams.csv (stream in uso e riserve) e candidati.csv (da verificare).
Solo stdlib Python 3.8+.

Uso:   python3 build.py           # scrive le playlist
       python3 build.py --check   # selftest + exit 1 se le playlist nel repo non corrispondono ai csv (CI)

channels.csv: lcn, tvg-id, name, group, logo, marchio, fonte
streams.csv:  piu' righe per canale, in ordine di preferenza
  a mano:     id (numero fisso nella playlist di debug, mai riusato), tvg-id, url, user-agent,
              va-su e non-va-su (esito delle prove sui dispositivi: samsung, firetv), note
  misurate:   stato, tipo, altezza, kbps, cifratura, ua-ko (le scrive `python3 check.py --update`)
              ritardo-ms, audio rispetto al video (`python3 check.py --sync --update`; vuoto = non misurato)
candidati.csv: stesse colonne, solo nella playlist di debug; per usarne uno si sposta la riga in streams.csv
Per ogni dispositivo si usa il primo stream vivo e compatibile; quelli con ritardo oltre MAX_DELAY solo per ultimi.
"""
import csv
import os
import sys

from check import MAX_DELAY

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUTS = {"iptv-it-hls.m3u": "hls", "iptv-it-hls-dash.m3u": "firetv", "iptv-it-hls-dash-samsung.m3u": "samsung"}
DEBUG = "iptv-it-debug.m3u"  # tutti gli stream, candidati compresi, da provare sulla TV

# guida esterna per i canali senza codice Smart IPTV
EPG = "https://www.open-epg.com/files/italy.xml.gz"


def pick(streams, device):
    """Primo stream vivo e compatibile; altrimenti il primo vivo, poi il primo: un canale non sparisce mai."""
    live = [s for s in streams if s["stato"] != "ko"]
    fit = [s for s in live if device not in s["non-va-su"].split()
           and not (device == "hls" and s["tipo"] == "dash")]  # "hls" = player che non leggono il DASH
    return min(fit or live or streams, key=lambda s: abs(int(s["ritardo-ms"] or 0)) > MAX_DELAY)


def entry(r, s, name, lcn=True):
    chno = f' tvg-chno="{r["lcn"]}"' if lcn else ""
    ua = f' user-agent="{s["user-agent"]}"' if s["user-agent"] else ""
    return (f'#EXTINF:-1 tvg-id="{r["tvg-id"]}"{chno} tvg-logo="{r["logo"]}" tvg-country="IT" '
            f'tvg-language="Italiano" group-title="{r["group"]}"{ua},{name}\n{s["url"]}\n')


def render(rows, streams, device):
    return f'#EXTM3U x-tvg-url="{EPG}"\n' + "".join(entry(r, pick(streams[r["tvg-id"]], device), r["name"]) for r in rows)


def render_debug(rows, streams, cands):
    """Una voce per stream, con il suo id; dove il server filtra lo user-agent (ua-ko) anche una per user-agent (001, 001b).
    UA-TV = nessun attributo: il dispositivo manda il proprio. CAND = candidato, KO = fermo all'ultima verifica."""
    out = "#EXTM3U\n"
    for r in rows:
        mine = [(s, "") for s in streams[r["tvg-id"]]] + [(s, " CAND") for s in cands.get(r["tvg-id"], [])]
        for s, tag in mine:
            for i, ua in enumerate(sorted({s["user-agent"]} | ({"", "HbbTV/1.6.1"} if s["ua-ko"] else set()))):
                res = f"{s['altezza']}p" if s["altezza"] not in ("", "0") else "?p"
                name = (f"{int(s['id']):03d}{chr(97 + i) if i else ''} {r['name']} {s['tipo'].upper()} {res}"
                        f"{' AES' if s['cifratura'] else ''} UA-{ua.split('/')[0] or 'TV'}{tag}"
                        f"{' KO' if s['stato'] == 'ko' else ''}")
                out += entry(r, {**s, "user-agent": ua}, name, lcn=False)
    return out


def _selftest():
    s = lambda u, **k: {**{"id": "1", "url": u, "stato": "ok", "tipo": "hls", "altezza": "720", "cifratura": "", "non-va-su": "",
                           "user-agent": "", "ua-ko": "", "ritardo-ms": ""}, **{a.replace("_", "-"): b for a, b in k.items()}}
    ss = [s("ko", stato="ko"), s("no", non_va_su="samsung"), s("ok")]
    assert pick(ss, "firetv")["url"] == "no" and pick(ss, "samsung")["url"] == "ok"
    assert pick(ss[:2], "samsung")["url"] == "no" and pick(ss[:1], "samsung")["url"] == "ko"
    assert pick([s("d", tipo="dash"), s("h")], "hls")["url"] == "h"
    late, near = s("late", ritardo_ms="-1700"), s("near", ritardo_ms="400")
    assert pick([late, near, s("x")], "firetv")["url"] == "near" and pick([late], "firetv")["url"] == "late"
    t = render_debug([{"lcn": "1", "tvg-id": "a", "name": "A", "logo": "", "group": "G"}],
                     {"a": [s("u1", id="7", ua_ko="vlc"), s("u2", id="2", stato="ko")]},
                     {"a": [s("u3", id="172", tipo="dash", altezza="900")]})
    assert [l.split(",")[-1] for l in t.splitlines() if l.startswith("#EXTINF")] == [
        "007 A HLS 720p UA-TV", "007b A HLS 720p UA-HbbTV", "002 A HLS 720p UA-TV KO", "172 A DASH 900p UA-TV CAND"], t


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    rows, streams, cands = load("channels.csv"), {}, {}
    for name, group in (("streams.csv", streams), ("candidati.csv", cands)):
        for s in load(name):  # input al confine: niente righe che rompono #EXTINF
            if not s["url"].startswith(("http://", "https://")) or '"' in s["user-agent"] or not s["id"].isdigit():
                sys.exit(f"{name}: riga non valida: {s}")
            group.setdefault(s["tvg-id"], []).append(s)
    for r in rows:
        if not (r["lcn"].isdigit() and r["tvg-id"] and r["name"]):
            sys.exit(f"channels.csv: riga non valida: {r}")
        if any('"' in r[k] for k in ("tvg-id", "name", "group", "logo")):
            sys.exit(f"channels.csv: virgolette non ammesse: {r['name']}")
        if r["tvg-id"] not in streams:
            sys.exit(f"streams.csv: nessuno stream per {r['tvg-id']}")
    rows.sort(key=lambda r: int(r["lcn"]))
    texts = {name: render(rows, streams, device) for name, device in OUTPUTS.items()}
    texts[DEBUG] = render_debug(rows, streams, cands)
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

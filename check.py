#!/usr/bin/env python3
"""Verifica autonoma delle playlist iptv-it-*.m3u. Solo stdlib Python 3.8+ (ffmpeg solo per --sync), nessuna AI.

Uso:   python3 check.py                  # report su stdout
       python3 check.py --offline        # solo controlli sui file, senza rete (CI)
       python3 check.py --telegram       # + notifica (env TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)
       python3 check.py --changes-only   # stdout solo se il report cambia (scheduler, cron)
       python3 check.py --update         # prova tutti gli stream di streams.csv e candidati.csv con piu' user-agent e aggiorna le misure
       python3 check.py --sync           # misura il ritardo audio/video degli stream con ritardo-ms compilato
                                         # (con --update lo scrive in streams.csv) e riprova i candidati
       python3 check.py --diff OLD NEW   # canali aggiunti/rimossi/modificati (file o URL), in markdown
Exit:  0 nessun problema confermato, 1 problemi confermati, 2 esito non affidabile (rete).

Anti falsi positivi:
  - controllo connessione prima di iniziare: se offline, nessun report;
  - ogni stream: playlist -> variante -> segmento, con verifica dei byte (TS/fMP4/AAC);
  - AES-128 standard con chiave scaricabile = OK; DRM (SAMPLE-AES, Widevine, FairPlay) = rotto;
  - un canale fallito viene ritentato (default 2 volte, a 60s di distanza);
  - se fallisce ancora, ffprobe (se installato) fa da seconda opinione;
  - se fallisce piu' del 50% dei canali, il problema e' locale: run scartato;
  - un canale e' "rotto" solo dopo N run consecutivi falliti (default 2, stato in .check-state.json).
Alternative: ogni run prova anche gli stream di streams.csv non in uso; se un canale si rompe, il report
indica quale alternativa funziona, o in mancanza quale candidato, con il numero della playlist di debug.
Un'alternativa ferma non genera notifiche.
Numerazione: le playlist sono generate da channels.csv (LCN ufficiale MIMIT, colonna fonte);
avvisa se il MIMIT pubblica una tabella nuova non ancora recepita.
"""
import argparse
import array
import concurrent.futures as cf
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

DEFAULT_UA = "Mozilla/5.0 (SMART-TV; Linux; Tizen 6.0) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/4.0 Chrome/76.0.3809.146 TV Safari/537.36"
UAS = {  # alcuni server filtrano lo user-agent: dispositivi di riferimento + player comuni
    "samsung": "Mozilla/5.0 (SMART-TV; LINUX; Tizen 4.0) AppleWebKit/538.1 (KHTML, like Gecko) Version/4.0 TV Safari/538.1",
    "firetv": "Dalvik/2.1.0 (Linux; U; Android 9; AFTMM Build/PS7633)",
    "exoplayer": "ExoPlayerLib/2.19.1",
    "hbbtv": "HbbTV/1.6.1",
    "vlc": "VLC/3.0.20 LibVLC/3.0.20",
    "ffmpeg": "Lavf/60.16.100",
}
CANARIES = ["https://www.google.com/generate_204", "https://www.cloudflare.com/cdn-cgi/trace", "https://www.rai.it/"]
TIMEOUT = 20
MAX_DELAY = 500  # ms: oltre, audio e video sono visibilmente sfasati e lo stream diventa l'ultima scelta
PLAYLISTS = ("iptv-it-hls.m3u", "iptv-it-hls-dash.m3u", "iptv-it-hls-dash-samsung.m3u")
MIMIT_PAGE = ("https://www.mimit.gov.it/it/comunicazioni/televisione/"
              "fornitori-di-servizi-di-media-audiovisivi-fsma/banda-700-fsma-nazionali")


class Bad(Exception):
    pass


def fetch(url, ua, limit):
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.geturl(), r.read(limit)
    except urllib.error.HTTPError as e:
        raise Bad(f"HTTP {e.code}")
    except urllib.error.URLError as e:
        raise Bad(f"rete: {e.reason}")
    except (TimeoutError, OSError) as e:
        raise Bad(f"rete: {e}")


def fetch_text(url, ua):
    url, body = fetch(url, ua, 2_000_000)
    return url, body.decode("utf-8", "replace").replace("\r", "")  # CRLF: "NONE\r" sembrerebbe un DRM


def read_text(path):
    if path.startswith(("http://", "https://")):
        return fetch(path, DEFAULT_UA, 5_000_000)[1].decode("utf-8-sig")
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def parse(path):
    lines = [l.strip() for l in read_text(path).splitlines()]
    chans, errs = [], []
    if not lines or not lines[0].startswith("#EXTM3U"):
        errs.append("header #EXTM3U mancante")
    for i, l in enumerate(lines):
        if not l.startswith("#EXTINF"):
            continue
        m = re.match(r"#EXTINF:-?\d+(.*),(.+)$", l)
        if not m:
            errs.append(f"riga {i + 1}: #EXTINF malformato")
            continue
        url = lines[i + 1] if i + 1 < len(lines) else ""
        name = m.group(2).strip()
        if not url.startswith(("http://", "https://")):
            errs.append(f"{name}: URL mancante dopo riga {i + 1}")
            continue
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
        chans.append(dict(attrs, name=name, url=url))
    return chans, errs


def lint(chans):
    errs = []
    for key in ("tvg-chno", "tvg-id", "url"):
        seen = {}
        for c in chans:
            if c.get(key):
                seen.setdefault(c[key], []).append(c["name"])
        errs += [f"{key} duplicato {k if key != 'url' else ''}: {', '.join(v)}".replace("  ", " ")
                 for k, v in seen.items() if len(v) > 1]
    for c in chans:
        missing = [k for k in ("tvg-id", "tvg-chno", "tvg-logo", "group-title") if not c.get(k)]
        if missing:
            errs.append(f"{c['name']}: manca {', '.join(missing)}")
    return errs


def lint_streams(rows, streams, cands=()):
    every = [*streams, *cands]
    ids, urls, nums = [r["tvg-id"] for r in rows], [s["url"] for s in every], [s["id"] for s in every]
    have = {s["tvg-id"] for s in streams}
    return ([f"stream: tvg-id sconosciuto {i}" for i in sorted({s["tvg-id"] for s in every} - set(ids))]
            + [f"streams.csv: nessuno stream per {i}" for i in ids if i not in have]
            + [f"stream: url duplicato {u}" for u in sorted({u for u in urls if urls.count(u) > 1})]
            + [f"stream: id mancante o duplicato '{n}'" for n in sorted({n for n in nums if not n.isdigit() or nums.count(n) > 1})]
            + [f"streams.csv: {s['id']} ha 'movie/' nell'url, Smart IPTV lo tratta come un film" for s in streams
               if "movie/" in s["url"].lower()])


def sibling(path, name):
    return (urllib.parse.urljoin(path, name) if "://" in path
            else os.path.join(os.path.dirname(os.path.abspath(path)), name))


def load_csv(path):
    """channels.csv, streams.csv o candidati.csv; assente = lista vuota (controlli relativi saltati)."""
    try:
        return list(csv.DictReader(read_text(path).splitlines()))
    except (OSError, Bad):
        return []


def mimit_new(rows):
    """Tabelle LCN pubblicate dal MIMIT e non ancora recepite in channels.csv (colonna fonte)."""
    try:
        html = fetch(MIMIT_PAGE, DEFAULT_UA, 2_000_000)[1].decode("utf-8", "replace")
    except Bad:
        return []  # sito irraggiungibile: nessun avviso, si riprova al prossimo run
    pdfs = set(re.findall(r'/(LCN_[^/"]+\.pdf)', html))
    if not pdfs:
        return ["pagina MIMIT cambiata: nessuna tabella LCN trovata, verificare a mano"]
    known = {r["fonte"] for r in rows}
    return [f"nuova tabella LCN MIMIT da recepire: {p}" for p in sorted(pdfs - known)]


def tokens(chans, warn_days):
    out, now = [], time.time()
    for c in chans:
        for exp in re.findall(r"(?:^|[?&~])exp=(\d{9,11})", c["url"]):
            days = (int(exp) - now) / 86400
            if days < warn_days:
                when = datetime.fromtimestamp(int(exp)).strftime("%Y-%m-%d")
                out.append(f"{c['name']}: token {'SCADUTO' if days < 0 else 'scade'} {when}")
    return out


def check_keys(text, url, ua):
    """True se i segmenti sono cifrati AES-128 con chiave scaricabile; Bad se DRM o chiave non valida."""
    enc = False
    for line in set(re.findall(r"#EXT-X-KEY:(.*)", text)):
        a = {k: v.strip('"') for k, v in re.findall(r'([A-Z-]+)=("[^"]*"|[^,]*)', line)}
        method, fmt = a.get("METHOD", "NONE"), a.get("KEYFORMAT", "identity")
        if method == "NONE":
            continue
        if method != "AES-128" or fmt != "identity":
            raise Bad(f"DRM ({method}, {fmt}): non riproducibile")
        _, key = fetch(urllib.parse.urljoin(url, a.get("URI", "")), ua, 64)
        if len(key) != 16:
            raise Bad("chiave AES-128 non valida")
        enc = True
    return enc


def valid_segment(b):
    return (
        (b[:1] == b"\x47" and (len(b) < 189 or b[188:189] == b"\x47"))  # MPEG-TS
        or b[:3] == b"ID3"  # audio impacchettato
        or (len(b) > 1 and b[0] == 0xFF and b[1] & 0xF0 == 0xF0)  # AAC ADTS
        or b[4:8] in (b"ftyp", b"styp", b"moof", b"sidx", b"emsg", b"prft")  # fMP4
    )


def check_media(url, ua, text=None):
    if text is None:
        url, text = fetch_text(url, ua)
    if "#EXTM3U" not in text[:200]:
        raise Bad("non e' una playlist HLS")
    enc = check_keys(text, url, ua)
    segs = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
    if not segs:
        raise Bad("playlist senza segmenti")
    seg = segs[-2] if len(segs) > 1 else segs[-1]  # vicino al live edge, gia' pubblicato
    _, b = fetch(urllib.parse.urljoin(url, seg), ua, 188 * 200)
    if not b:
        raise Bad("segmento vuoto")
    if not enc and not valid_segment(b):  # ponytail: segmenti AES-128 non decifrabili con stdlib, basta chiave valida
        raise Bad("segmento non riconosciuto (non e' video/audio)")
    return enc


def check_dash(url, ua, mpd):
    """MPD live con SegmentTemplate $Number$: niente DRM, init + segmento video dietro il live edge validi."""
    if "ContentProtection" in mpd:
        raise Bad("DRM (DASH ContentProtection): non riproducibile")
    mpd = re.sub(r"<!--.*?-->", "", mpd, flags=re.S)
    video = re.search(r'<AdaptationSet[^>]*mimeType="video/mp4".*?</AdaptationSet>', mpd, re.S)
    tpl = video and re.search(r"<SegmentTemplate([^>]*)/?>", video.group(0))
    rep = video and re.search(r'<Representation[^>]*id="([^"]+)"[^>]*>(?:\s*<BaseURL>([^<]*)</BaseURL>)?', video.group(0))
    if not (tpl and rep):
        raise Bad("MPD senza SegmentTemplate video")
    t = dict(re.findall(r'(\w+)="([^"]*)"', tpl.group(1)))
    base = urllib.parse.urljoin(url, (re.search(r"<BaseURL>([^<]*)</BaseURL>", mpd) or [None, ""])[1])
    base = urllib.parse.urljoin(base, rep.group(2) or "")
    fill = lambda s, n=0: s.replace("$RepresentationID$", rep.group(1)).replace("$Number$", str(n))
    _, init = fetch(urllib.parse.urljoin(base, fill(t["initialization"])), ua, 4096)
    if init[4:8] != b"ftyp":
        raise Bad("init DASH non valido")
    if "duration" not in t or "$Number$" not in t.get("media", ""):
        return  # ponytail: SegmentTimeline non gestito, basta init valido
    start = re.search(r'availabilityStartTime="([^"]+)"', mpd).group(1).replace("Z", "+00:00")
    seg = int(t["duration"]) / int(t.get("timescale", 1))
    n = int((time.time() - datetime.fromisoformat(start).timestamp()) // seg) + int(t.get("startNumber", 1)) - 3
    _, b = fetch(urllib.parse.urljoin(base, fill(t["media"], n)), ua, 4096)
    if not valid_segment(b):
        raise Bad("segmento DASH non riconosciuto")


def probe(url, ua, full=True):
    """Verifica lo stream con quello user-agent e misura il massimo tra le varianti che funzionano davvero.
    full=False: basta la prima variante valida (per confrontare gli user-agent senza rifare tutte le misure)."""
    url, text = fetch_text(url, ua)
    num = lambda rx, t: max(map(int, re.findall(rx, t)), default=0)
    if "<MPD" in text[:1000]:
        check_dash(url, ua, text)
        video = re.search(r'<AdaptationSet[^>]*mimeType="video/mp4".*?</AdaptationSet>', text, re.S).group(0)
        return {"tipo": "dash", "altezza": num(r'\b(?:maxH|h)eight="(\d+)"', video),
                "kbps": num(r'\bbandwidth="(\d+)"', video) // 1000, "cifratura": ""}
    if "#EXTM3U" not in text[:200]:
        raise Bad("non e' una playlist HLS")
    lines = text.splitlines()
    variants = [(l, urllib.parse.urljoin(url, lines[i + 1].strip())) for i, l in enumerate(lines[:-1])
                if l.startswith("#EXT-X-STREAM-INF")]
    good, errors = [], []
    for attrs, v in variants or [("", url)]:  # ponytail: tracce audio separate non verificate
        try:
            enc = check_media(v, ua, None if variants else text)
        except Bad as e:
            errors.append(str(e))
            continue
        good.append((num(r"RESOLUTION=\d+x(\d+)", attrs), num(r"[:,]BANDWIDTH=(\d+)", attrs) // 1000, enc))
        if not full:
            break
    if not good:
        raise Bad(f"nessuna variante funzionante ({errors[0]})" if variants else errors[0])
    return {"tipo": "hls", "altezza": max(g[0] for g in good), "kbps": max(g[1] for g in good),
            "cifratura": "AES-128" if any(g[2] for g in good) else ""}


def ffprobe_ok(c):
    exe = shutil.which("ffprobe")
    if not exe:
        return False
    cmd = [exe, "-v", "error", "-rw_timeout", "15000000", "-user_agent", c.get("user-agent") or DEFAULT_UA,
           "-show_entries", "stream=codec_type", "-of", "csv=p=0", c["url"]]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    except subprocess.TimeoutExpired:
        return False
    return "video" in out or "audio" in out


def run_checks(chans, retries, wait, workers):
    """-> (falliti {url: motivo}, misure {url: probe()})"""
    info = {}

    def one(c):
        try:
            info[c["url"]] = probe(c["url"], c.get("user-agent") or DEFAULT_UA)
            return None
        except Bad as e:
            return str(e)
        except Exception as e:  # mai crashare per un canale
            return f"errore inatteso: {e}"

    fails = {}
    pending = chans
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(wait)
        with cf.ThreadPoolExecutor(workers) as ex:
            res = list(ex.map(one, pending))
        fails = {c["url"]: r for c, r in zip(pending, res) if r}
        pending = [c for c in pending if c["url"] in fails]
        if not pending:
            break
    for c in pending:  # seconda opinione; ffprobe ignora il DRM solo a volte, quindi il DRM resta rotto
        if not fails[c["url"]].startswith("DRM") and ffprobe_ok(c):
            del fails[c["url"]]
    return fails, info


def bad_uas(url):
    """User-agent rifiutati dal server (tre tentativi distanziati: alcune CDN danno errori casuali)."""
    def ok(ua):
        for i in range(3):
            time.sleep(5 * i)
            try:
                probe(url, ua, full=False)
                return True
            except Exception:
                pass
        return False
    return [name for name, ua in UAS.items() if not ok(ua)]


def save_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def update(src, a):
    """Misura ogni stream e riscrive le colonne stato, tipo, altezza, kbps, cifratura, ua-ko."""
    files = {p: load_csv(p) for p in (sibling(src, "streams.csv"), sibling(src, "candidati.csv"))}
    streams = [s for rows in files.values() for s in rows]
    names = {r["tvg-id"]: r["name"] for r in load_csv(src)}
    if not streams or not online():
        print("streams.csv assente o nessuna connessione: niente da aggiornare.")
        return 2
    fails, info = run_checks([dict(s, name=names.get(s["tvg-id"], s["tvg-id"])) for s in streams],
                             a.retries, a.retry_wait, a.workers)
    if len(fails) / len(streams) > a.max_fail_ratio:
        print(f"{len(fails)}/{len(streams)} stream falliti: probabile problema di rete locale, file non modificato.")
        return 2
    alive = [s for s in streams if s["url"] in info]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        uas = dict(zip([s["url"] for s in alive], ex.map(bad_uas, [s["url"] for s in alive])))
    for s in streams:
        u = s["url"]
        s["stato"] = "ko" if u in fails else "ok"
        # se fallisce, o se la playlist non dichiara risoluzione e bitrate, restano gli ultimi valori noti
        s.update({k: v for k, v in info.get(u, {}).items() if v or k == "cifratura"})
        if u in uas:
            s["ua-ko"] = " ".join(uas[u])
        print(f"{s['stato']} | {names.get(s['tvg-id'], s['tvg-id'])} | {s['tipo']} {s['altezza']}p {s['kbps']} kbps"
              f"{' ' + s['cifratura'] if s['cifratura'] else ''}{' | rifiuta: ' + s['ua-ko'] if s['ua-ko'] else ''}"
              f"{' | ' + fails[u] if u in fails else ''} | {u[:110]}")
    for path, rows in files.items():
        if rows:
            save_csv(path, rows)
    print(f"\n{len(streams) - len(fails)}/{len(streams)} stream OK. Ora: python3 build.py")
    return 0


def lag(a, b, lo, hi):
    """(correlazione, spostamento) che allinea meglio b ad a."""
    best = (-2.0, 0)
    for d in range(lo, hi):
        i = max(0, -d)
        n = min(len(a) - i, len(b) - i - d)
        if n < 500:
            continue
        x, y = a[i:i + n], b[i + d:i + d + n]
        mx, my = sum(x) / n, sum(y) / n
        sx, sy = math.sqrt(sum((p - mx) ** 2 for p in x)), math.sqrt(sum((q - my) ** 2 for q in y))
        if sx and sy:
            best = max(best, (sum((p - mx) * (q - my) for p, q in zip(x, y)) / sx / sy, d))
    return best


def av_series(s, path, secs=100):
    """Registra lo stream -> (movimento video a 25/s, volume audio a 50/s, inizio video, inizio audio)."""
    run = lambda *c: subprocess.run(c, capture_output=True, timeout=secs * 3, stdin=subprocess.DEVNULL).stdout
    # ffmpeg recenti rifiutano i segmenti senza estensione nota, quelli vecchi non hanno l'opzione
    picky = ["-extension_picky", "0"] if b"extension_picky" in run("ffmpeg", "-v", "error", "-h", "demuxer=hls") else []
    run("ffmpeg", "-v", "error", "-y", "-rw_timeout", "20000000", "-user_agent", s["user-agent"] or DEFAULT_UA, *picky,
        "-allowed_extensions", "ALL", "-i", s["url"], "-map", "0:v:0", "-map", "0:a:0", "-t", str(secs), "-c", "copy", path)
    start = [float(run("ffprobe", "-v", "error", "-select_streams", k, "-show_entries", "stream=start_time", "-of",
                       "csv=p=0", path).split()[0].strip(b",")) for k in "va"]
    v = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-vf", "fps=25,scale=32:18,format=gray", "-f", "rawvideo", "-")
    frames = [v[i:i + 576] for i in range(0, len(v) - 575, 576)]
    move = [min(40, sum(abs(p - q) for p, q in zip(x, y)) / 576) for x, y in zip(frames, frames[1:])]
    pcm = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "-")
    pcm = array.array("h", pcm[:len(pcm) // 2 * 2])
    return move, [math.log1p(sum(map(abs, pcm[i:i + 160])) / 160) for i in range(0, len(pcm) - 160, 160)], *start


def av_delay(s, ref):
    """Ritardo dell'audio sul video in ms, rispetto a ref (stesso canale); None se la misura non e' affidabile."""
    try:
        with tempfile.TemporaryDirectory() as d, cf.ThreadPoolExecutor(2) as ex:
            (va, aa, sva, saa), (vb, ab, svb, sab) = ex.map(av_series, (s, ref), (os.path.join(d, "a.ts"), os.path.join(d, "b.ts")))
        cv, dv = lag(va, vb, -1900, 1900)
        video, base = dv / 25 + svb - sva, sab - saa
        mid = int((video - base) * 50)
        ca, da = lag(aa, ab, mid - 200, mid + 200)
        return round(1000 * (da / 50 + base - video)) if min(cv, ca) > 0.9 else None
    except (IndexError, ValueError, subprocess.TimeoutExpired):  # registrazione fallita o vuota
        return None


def sync(src, a):
    """Rimisura gli stream con ritardo-ms compilato. Avvisa se un ritardo compare, o se sparisce per --confirm run di fila."""
    path = sibling(src, "streams.csv")
    streams, cands, names = load_csv(path), load_csv(sibling(src, "candidati.csv")), {r["tvg-id"]: r["name"] for r in load_csv(src)}
    if not shutil.which("ffmpeg") or not online():
        if not a.changes_only:
            print("--sync richiede ffmpeg e una connessione internet.")
        return 2
    rows, late = [s for s in streams if s["ritardo-ms"]], lambda ms: abs(int(ms)) > MAX_DELAY

    def one(s):
        refs = [r for r in streams if r["tvg-id"] == s["tvg-id"] and r["tipo"] == "hls" and r["stato"] != "ko"
                and not r["ritardo-ms"]]  # ponytail: niente DASH come riferimento, ffmpeg si blocca sui live Rai
        if not refs:
            return None
        ref = min(refs, key=lambda r: bool(r["cifratura"]))
        ms = av_delay(s, ref)
        if ms is not None and late(ms) != late(s["ritardo-ms"]):  # cambiato: si crede solo a due misure concordi
            again = av_delay(s, ref)
            ms = again if again is not None and late(again) == late(ms) else None
        return ms

    with cf.ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, rows))
    state = load_state(a.state)
    prev, cur, news, lines = state.get("sync", {}), {}, [], []
    for s, ms in zip(rows, res):
        name = f"{int(s['id']):03d} {names.get(s['tvg-id'], s['tvg-id'])}"
        lines.append(f"  - {name}: {'non misurabile' if ms is None else f'{ms} ms'} (in streams.csv: {s['ritardo-ms']})")
        if ms is None:
            cur[s["url"]] = prev.get(s["url"], 0)
        elif late(ms) != late(s["ritardo-ms"]):
            cur[s["url"]] = prev.get(s["url"], 0) + 1
            if late(ms) or cur[s["url"]] >= a.confirm:
                news.append(f"{name}: ritardo audio/video {'comparso' if late(ms) else 'sparito'}")
        if ms is not None and a.update:
            s["ritardo-ms"] = str(ms)
    fails, _ = run_checks(cands, a.retries, a.retry_wait, a.workers) if cands else ({}, {})
    report = "\n".join(["SmartIPTV-IT: ritardo audio/video", *(f"  ! {n}" for n in news), *lines,
                        f"Candidati: {len(cands) - len(fails)}/{len(cands)} rispondono"])
    key = json.dumps(sorted(news)) if news else ""
    if not a.changes_only or (key and key != state.get("sync_notified")):
        print(report)
    if a.telegram and key and key != state.get("sync_notified"):
        telegram(report)
    if a.update and rows:
        save_csv(path, streams)
    if a.telegram or a.changes_only:
        state["sync_notified"] = key
    state.update(sync=cur, candidati_ko=sorted(fails))
    with open(a.state, "w") as f:
        json.dump(state, f, indent=1)
    return 1 if news else 0


def online():
    for u in CANARIES:
        try:
            fetch(u, DEFAULT_UA, 1024)
            return True
        except Bad:
            pass
    return False


def telegram(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        sys.exit("TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID richiesti per --telegram")
    for i in range(0, len(text), 4000):
        data = urllib.parse.urlencode({"chat_id": chat, "text": text[i:i + 4000]}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=TIMEOUT)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--playlist", action="append", help="file locale o URL, ripetibile (default: le tre playlist)")
    ap.add_argument("--channels", help="sorgente (default: channels.csv accanto alla prima playlist)")
    ap.add_argument("--offline", action="store_true", help="solo controlli sui file, senza rete")
    ap.add_argument("--update", action="store_true", help="misura tutti gli stream e aggiorna i csv")
    ap.add_argument("--sync", action="store_true", help="misura il ritardo audio/video (richiede ffmpeg)")
    ap.add_argument("--state", default=os.path.join(here, ".check-state.json"))
    ap.add_argument("--confirm", type=int, default=2, help="run consecutivi falliti prima di segnalare (default 2)")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--retry-wait", type=int, default=60, help="secondi tra i tentativi")
    ap.add_argument("--warn-days", type=int, default=30, help="avvisa token in scadenza entro N giorni")
    ap.add_argument("--max-fail-ratio", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--telegram", action="store_true", help="notifica solo quando il report cambia")
    ap.add_argument("--changes-only", action="store_true",
                    help="stdout vuoto salvo report cambiato (per scheduler che inoltrano lo stdout)")
    a = ap.parse_args()
    if a.sync or a.update:
        return (sync if a.sync else update)(a.channels or os.path.join(here, "channels.csv"), a)

    playlists = a.playlist or [os.path.join(here, f) for f in PLAYLISTS]
    chans, errs = [], []
    for pl in playlists:  # lint per playlist; stream controllati una volta sola (dedup per URL)
        cs, es = parse(pl)
        tag = "" if len(playlists) == 1 else f"{os.path.basename(urllib.parse.urlparse(pl).path)}: "
        errs += [tag + e for e in es + lint(cs)]
        chans += [c for c in cs if c["url"] not in {x["url"] for x in chans}]
    toks = tokens(chans, a.warn_days)
    numbering = []
    src = a.channels or sibling(playlists[0], "channels.csv")
    lcn_rows, streams, cands = load_csv(src), load_csv(sibling(src, "streams.csv")), load_csv(sibling(src, "candidati.csv"))
    if streams:
        errs += lint_streams(lcn_rows, streams, cands)
    if a.offline:
        print("\n".join(errs) or "file OK")
        return 1 if errs else 0
    used, by_id = {c["url"] for c in chans}, {r["tvg-id"]: r["name"] for r in lcn_rows}
    alts = [dict(s, name=by_id.get(s["tvg-id"], s["tvg-id"])) for s in streams if s["url"] not in used]

    if not online():
        if not a.changes_only:
            print("Nessuna connessione internet: controllo stream saltato, nessun report.")
        return 2
    if lcn_rows:
        numbering += mimit_new(lcn_rows)
    allfails, _ = run_checks(chans + alts, a.retries, a.retry_wait, a.workers)
    fails = {u: r for u, r in allfails.items() if u in used}
    if chans and len(fails) / len(chans) > a.max_fail_ratio:
        if not a.changes_only:
            print(f"{len(fails)}/{len(chans)} canali falliti: probabile problema di rete locale, run scartato.")
        return 2

    state = load_state(a.state)
    prev = state.get("fails", {})
    names = {c["url"]: c["name"] for c in chans}
    cur = {u: {"n": prev.get(u, {}).get("n", 0) + 1, "reason": r} for u, r in fails.items()}
    bad = sorted(names[u] for u, v in cur.items() if v["n"] >= a.confirm)
    ids = {c["url"]: c.get("tvg-id") for c in chans}

    def alt(u):
        ok = [s for s in alts if s["tvg-id"] == ids[u] and s["url"] not in allfails]
        mine = [s for s in cands if s["tvg-id"] == ids[u]] if not ok else []
        dead = run_checks(mine, 0, 0, a.workers)[0] if mine else {}
        ok, kind = ok or [s for s in mine if s["url"] not in dead], "alternativa" if ok else "candidato da provare"
        return (f"\n    {kind} OK: {int(ok[0]['id']):03d} {ok[0]['url']}" if ok
                else "\n    nessuna alternativa funzionante" if alts else "")

    broken = [f"{names[u]}: {v['reason']} ({v['n']} run){alt(u)}" for u, v in cur.items() if v["n"] >= a.confirm]
    watch = [f"{names[u]}: {v['reason']} ({v['n']}/{a.confirm})" for u, v in cur.items() if v["n"] < a.confirm]
    recovered = [names[u] for u, v in prev.items() if u in names and u not in cur and v["n"] >= a.confirm]

    sections = [("STREAM ROTTI", broken), ("TORNATI OK", recovered), ("PLAYLIST", errs), ("NUMERAZIONE", numbering),
                ("TOKEN", toks)]
    body = "\n".join(f"\n{t}\n" + "\n".join(f"  - {x}" for x in xs) for t, xs in sections if xs)
    report = f"SmartIPTV-IT: {len(chans) - len(fails)}/{len(chans)} stream OK{body}"
    dead = [f"{s['name']}: {allfails[s['url']]} | {s['url']}" for s in alts if s["url"] in allfails]
    notify = a.telegram or a.changes_only
    key = json.dumps([bad, recovered, errs, numbering, toks]) if body else ""  # senza contatori/motivi: niente rinotifiche
    changed = bool(key) and key != state.get("notified")
    if not a.changes_only:
        if alts:
            print(f"Alternative: {len(alts) - len(dead)}/{len(alts)} OK" + "".join(f"\n  - {x}" for x in dead) + "\n")
        print(report + ("\n\nIN OSSERVAZIONE (non segnalati)\n" + "\n".join(f"  - {x}" for x in watch) if watch else ""))
    elif changed:
        print(report)
    if a.telegram and changed:
        telegram(report)
    state.update(fails=cur, notified=key if notify else state.get("notified"),
                 last_run=datetime.now().isoformat(timespec="seconds"))
    json.dump(state, open(a.state, "w"), indent=1)
    return 1 if broken or errs or numbering or toks else 0


def diff(old, new):
    """Canali aggiunti/rimossi/modificati tra due playlist (chiave tvg-id, poi nome), in markdown."""
    def keyed(chans):  # tvg-id; se condiviso (varianti dello stesso canale) anche il nome
        ids = [c.get("tvg-id") or c["name"] for c in chans]
        return {(i if ids.count(i) == 1 else f"{i}|{c['name']}"): c for i, c in zip(ids, chans)}
    o, n = keyed(old), keyed(new)
    by_name = {c["name"]: k for k, c in o.items() if k not in n}
    for k in [k for k, c in n.items() if k not in o and c["name"] in by_name]:  # tvg-id cambiato
        o[k] = o.pop(by_name[n[k]["name"]])
    fields = ("name", "tvg-id", "tvg-chno", "url", "tvg-logo", "group-title", "user-agent")
    row = lambda c: f"| {c.get('tvg-chno', '')} | {c['name']} |"
    added = [row(n[k]) for k in n if k not in o]
    removed = [row(o[k]) for k in o if k not in n]
    changed = [f"| {n[k].get('tvg-chno', '')} | {n[k]['name']} | "
               + ", ".join(f if f == "url" else f"{f}: {o[k].get(f, '-')} → {n[k].get(f, '-')}"
                           for f in fields if o[k].get(f) != n[k].get(f)) + " |"
               for k in n if k in o and any(o[k].get(f) != n[k].get(f) for f in fields)]
    out = []
    for title, rows, head in (("Aggiunti", added, "| LCN | Canale |\n|---|---|"),
                              ("Rimossi", removed, "| LCN | Canale |\n|---|---|"),
                              ("Modificati", changed, "| LCN | Canale | Cosa |\n|---|---|---|")):
        out.append(f"**{title} ({len(rows)})**" + (f"\n\n{head}\n" + "\n".join(rows) if rows else ": nessuno"))
    return "\n\n".join(out)


def _selftest():
    assert valid_segment(b"\x47" + b"\0" * 187 + b"\x47")
    assert valid_segment(b"\0\0\0\x18ftypiso6") and valid_segment(b"ID3\x04") and valid_segment(b"\xff\xf1")
    assert not valid_segment(b"<html>") and not valid_segment(b"\x13\x37" * 100)
    assert check_keys("#EXT-X-KEY:METHOD=NONE", "", "") is False
    for drm in ('#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x"', '#EXT-X-KEY:METHOD=AES-128,KEYFORMAT="com.widevine",URI="x"'):
        try:
            check_keys(drm, "", "")
            raise AssertionError(drm)
        except Bad as e:
            assert str(e).startswith("DRM")
    c = [{"name": "A", "url": "u1", "tvg-chno": "1"}, {"name": "B", "url": "u2", "tvg-chno": "1"}]
    assert any("tvg-chno duplicato 1" in e for e in lint(c))
    assert tokens([{"name": "T", "url": "x?hdnts=st=1~exp=1000000000~acl"}], 30)[0].startswith("T: token SCADUTO")
    a = [{"name": "A", "tvg-id": "a", "tvg-chno": "1", "url": "u"}, {"name": "B", "tvg-id": "b", "url": "u"}]
    b = [{"name": "A", "tvg-id": "a", "tvg-chno": "2", "url": "u2"}, {"name": "C", "tvg-id": "c", "url": "u"}]
    d = diff(a, b)
    assert "Aggiunti (1)" in d and "| C |" in d and "Rimossi (1)" in d and "| B |" in d
    assert "tvg-chno: 1 → 2, url" in d
    d = diff([{"name": "X", "tvg-id": "x1", "url": "u"}], [{"name": "X", "tvg-id": "x2", "url": "u"}])
    assert "Aggiunti (0)" in d and "tvg-id: x1 → x2" in d
    d = diff([{"name": "X", "tvg-id": "x", "url": "u"}],
             [{"name": "X", "tvg-id": "x", "url": "u"}, {"name": "X (DASH)", "tvg-id": "x", "url": "v"}])
    assert "Aggiunti (1)" in d and "X (DASH)" in d and "Modificati (0)" in d
    for bad in ("<MPD><ContentProtection/></MPD>", "<MPD></MPD>"):
        try:
            check_dash("https://x/", "", bad)
            raise AssertionError(bad)
        except Bad:
            pass
    global fetch
    real, seg = fetch, b"\x47" + b"\0" * 187 + b"\x47"
    var = "#EXT-X-STREAM-INF:AVERAGE-BANDWIDTH=9,BANDWIDTH={}000,RESOLUTION=1x{}\r\n{}\r\n"
    pages = {"h://m": ("#EXTM3U\r\n" + var.format(9000, 1080, "h://ko") + var.format(3000, 720, "h://a")
                       + var.format(1000, 360, "h://b")).encode(),
             "h://a": b"#EXTM3U\r\n#EXT-X-KEY:METHOD=NONE\r\nh://s\r\n", "h://b": b"#EXTM3U\nh://s\n", "h://s": seg,
             "h://e": b'#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="h://k"\nh://s\n', "h://k": b"k" * 16}

    def fake(url, ua, limit):
        if url not in pages:
            raise Bad("HTTP 404")
        return url, pages[url]
    fetch = fake
    try:  # massimo tra le varianti vive (non la 1080p morta); CRLF non e' DRM; AES-128 riconosciuto
        assert probe("h://m", "") == {"tipo": "hls", "altezza": 720, "kbps": 3000, "cifratura": ""}
        assert probe("h://e", "")["cifratura"] == "AES-128"
    finally:
        fetch = real
    e = lint_streams([{"tvg-id": "a"}, {"tvg-id": "b"}], [{"id": "1", "tvg-id": "a", "url": "u"}],
                     [{"id": "1", "tvg-id": "z", "url": "u"}])
    assert len(e) == 4, e  # tvg-id sconosciuto, canale senza stream, url e id duplicati
    noise = [(i * i * 7919 + i * 104729) % 1009 for i in range(1500)]
    corr, d = lag(noise[40:1300], noise, -100, 100)
    assert d == 40 and corr > 0.99, (corr, d)
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--diff"] and len(sys.argv) == 4:
        print(diff(parse(sys.argv[2])[0], parse(sys.argv[3])[0]))
        sys.exit(0)
    if sys.argv[1:] == ["--selftest"]:
        _selftest()
        sys.exit(0)
    sys.exit(main())

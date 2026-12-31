# 📝 Note sugli stream

Cosa abbiamo scoperto provando gli stream su un Samsung 2018 (Tizen 4) e su una Xiaomi con Fire TV, entrambi con Smart IPTV. Ultime prove: 29 dicembre 2026.

## 📱 Cosa va e dove

| Tipo di stream | Samsung | Fire TV |
| --- | --- | --- |
| HLS in chiaro | ✅ | ✅ |
| HLS cifrato Rai da Akamai (Rai 1) | ✅ | ✅ |
| HLS cifrato Rai da `netrw` (Rai 2, 3, Premium, Gulp, Yoyo...) | ❌ | ✅ |
| DASH Rai, un solo livello di qualità | ✅ | ✅ |
| DASH Mediaset `manifest.mpd`, più livelli | 🐢 la qualità sale lentamente | non provato |

- **Non è la cifratura.** Rai 1 è cifrato e sul Samsung va: il problema è come `netrw` confeziona l'HLS.
- **Lo user-agent non cambia l'esito** sul Samsung. Conta solo per il relinker Rai (`mediapolis.rai.it`), che rifiuta VLC e FFmpeg.
- **IPTV Extreme** non riproduce il DASH: usa la playlist solo HLS.

## ⚠️ Problemi noti

| Sintomo | Causa | Cosa fare |
| --- | --- | --- |
| Il canale appare come un film (play, pausa, stop) e senza EPG | probabile: `movie/` nell'URL | usare un altro indirizzo; `check.py` lo segnala |
| Molti canali Rai fermi insieme, errori 503/504 | relinker Rai giù | aspettare: gli stream sono sani |
| Labiale fuori sincrono | ritardo già nella fonte | `ritardo-ms` in `streams.csv`, oltre 500 ms lo stream va per ultimo |
| 1080p che non sembra 1080p | video ingrandito alla fonte | la risoluzione dichiarata non garantisce il dettaglio |
| HTTP 451 isolati da Mediaset | errori casuali della CDN | riprovare |

## 🔊 Ritardo audio/video

I feed 1080p di `d3k8wzt41aflvx.cloudfront.net` possono avere l'audio sfasato, in misura diversa per canale. `python3 check.py --sync` li confronta con un altro stream dello stesso canale; i valori sono nella colonna `ritardo-ms`. Può essere temporaneo, quindi va rimisurato.

## 🗂️ Dove si trovano gli stream

| Fonte | Note |
| --- | --- |
| `<canale>3-live.akamaized.net` | HLS Rai in chiaro, 720p, senza relinker |
| `<canale>1-dash-live.akamaized.net` | DASH Rai in chiaro, fino a 900p, senza relinker (Rai 1 è DRM) |
| `<canale>1-push.cdn.netrw.it/rai/dash` | come sopra, altra CDN |
| `live02-seg`, `live02-col` `.cdn.mediaset.net` | HLS Mediaset fino a 1080p; anche K2 e Frisbee |
| `live03-col.cdn.mediaset.net` | DASH Mediaset; `manifest_hd.mpd` ha solo il 1080p |
| `d3k8wzt41aflvx.cloudfront.net`, `cdn-redge.media`, IP diretti | gestore non noto: possono sparire, tenere una riserva |

Una playlist che risponde non basta: vanno verificati variante, segmento video, logo a schermo e labiale. La prova finale è sempre la TV.

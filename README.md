<div align="center">

# 📺 SmartIPTV-IT

Canali italiani in chiaro, testati su [Smart IPTV](https://siptv.app).

[![check](https://github.com/francio87/SmartIPTV-IT/actions/workflows/check.yml/badge.svg)](https://github.com/francio87/SmartIPTV-IT/actions/workflows/check.yml)
[![release](https://img.shields.io/github/v/release/francio87/SmartIPTV-IT?label=release)](../../releases/latest)
![LCN](https://img.shields.io/badge/numerazione-LCN%20ufficiale-green)

</div>

## 🚀 Playlist

| | Playlist | Quando |
| --- | --- | --- |
| ⭐ | [`iptv-it-hls.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls.m3u) | solo HLS: va sulla maggior parte dei player |
| 🔥 | [`iptv-it-hls-dash.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls-dash.m3u) | HLS e DASH: qualità migliore, se il player legge il DASH |
| 🔁 | [`iptv-it-hls-dash-samsung.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls-dash-samsung.m3u) | HLS e DASH, senza gli stream che i Samsung non riproducono |
| 🧪 | [`iptv-it-debug.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-debug.m3u) | tutti gli stream trovati, solo per le prove |

Una non va? Prova un'altra.

| 📱 Dispositivo | Playlist |
| --- | --- |
| Samsung 2018 (Tizen 4) | 🔁 Samsung |
| Xiaomi / Fire TV | 🔥 HLS e DASH |
| IPTV Extreme | ⭐ solo HLS |

<details>
<summary>❓ Perché più playlist</summary>

Alcuni player non riproducono certi stream HLS cifrati della Rai (AES-128, non DRM); altri non riproducono il DASH. Ogni playlist usa lo stream migliore tra quelli che il suo dispositivo supporta. Dettagli in [`NOTE.md`](NOTE.md).
</details>

## 📌 URL fissi sulla TV

Gli URL non cambiano mai: si caricano una volta sola, il contenuto lo aggiorna GitHub. Su Smart IPTV si possono caricare insieme, fino a 10 playlist per TV:

1. la playlist del dispositivo, dalla tabella qui sopra;
2. la playlist di debug;
3. la playlist di prova, con lo stesso nome file ma dal branch `test`.

| Playlist di prova | URL |
| --- | --- |
| ⭐ solo HLS | `https://raw.githubusercontent.com/francio87/SmartIPTV-IT/test/iptv-it-hls.m3u` |
| 🔥 HLS e DASH | `https://raw.githubusercontent.com/francio87/SmartIPTV-IT/test/iptv-it-hls-dash.m3u` |
| 🔁 Samsung | `https://raw.githubusercontent.com/francio87/SmartIPTV-IT/test/iptv-it-hls-dash-samsung.m3u` |

La playlist di prova contiene solo i canali aggiunti o modificati dalle PR aperte, nel gruppo `TEST` e con il numero della PR nel nome (`Frisbee - PR 21`). Si aggiorna quando una PR viene aperta, modificata o chiusa. Se non c'è nulla da provare, resta una sola voce che lo dice.

## 🔢 Numerazione e guida

Numeri = LCN ufficiale del digitale terrestre ([MIMIT](https://www.mimit.gov.it/it/comunicazioni/televisione/fornitori-di-servizi-di-media-audiovisivi-fsma/banda-700-fsma-nazionali)). `tvg-id` = codici EPG di Smart IPTV. RDS Social TV usa la guida esterna Open EPG (`x-tvg-url`): al caricamento della playlist su Smart IPTV attivare **Detect EPG**.

## 🧪 Un canale non va?

Carica la playlist di debug e prova le altre voci dello stesso canale. Ogni nome dice cosa stai guardando:

`007b Rai 2 HLS 1080p AES UA-HbbTV`

| Parte | Significato |
| --- | --- |
| `007` | numero dello stream: è suo per sempre, anche se la playlist cambia |
| `b` | stesso stream con un altro user-agent |
| `HLS` / `DASH`, `1080p` | tipo e risoluzione massima dichiarata |
| `AES` | cifrato, non DRM |
| `UA-TV` | user-agent del dispositivo; altrimenti quello indicato |
| `CAND` | candidato: risponde, ma non è ancora verificato |
| `KO` | fermo all'ultima verifica |

## 🛠️ Modificare i canali

Le playlist sono generate da tre file:

- [`channels.csv`](channels.csv): una riga per canale (numero, nome, logo, EPG);
- [`streams.csv`](streams.csv): stream in uso e riserve, in ordine di preferenza, con misure ed esito delle prove sui dispositivi;
- [`candidati.csv`](candidati.csv): altri stream trovati, solo nella playlist di debug. Per usarne uno si sposta la riga in `streams.csv`.

```bash
python3 check.py --update          # prova tutti gli stream e aggiorna le misure
python3 check.py --sync --update   # misura il ritardo audio/video (richiede ffmpeg)
python3 build.py                   # sceglie lo stream per ogni dispositivo e rigenera le playlist
python3 check.py                   # verifica stream in uso e riserve
```

Uno stream non va su un dispositivo? Scrivi `samsung` o `firetv` nella colonna `non-va-su`: la playlist passa al successivo. Se va, scrivilo in `va-su`. Con un ritardo audio oltre 500 ms uno stream si usa solo se non c'è altro.

Basta modificare i csv: a ogni PR e a ogni modifica su `main` la CI rilancia `build.py`, controlla i file e salva le playlist aggiornate. Quando cambiano, una [release](../../releases) le pubblica tutte con il changelog.

## 🙏 Crediti

[Tundrak/IPTV-Italia](https://github.com/Tundrak/IPTV-Italia) · [pasq96/IPTV-Italia](https://github.com/pasq96/IPTV-Italia)

<sub>Il repository non ospita flussi video, solo link pubblici.</sub>

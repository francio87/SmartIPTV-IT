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
| ⭐ | [`iptv-it-hls.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls.m3u) | prima scelta: solo HLS, va sulla maggior parte dei player |
| 🔁 | [`iptv-it-dash-variant.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-dash-variant.m3u) | Samsung, o se qualche canale Rai non parte |
| 🔥 | [`iptv-it-firetv.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-firetv.m3u) | Fire TV: qualità migliore, HLS e DASH |

Una non va? Prova un'altra.

| 📱 Dispositivo | Playlist |
| --- | --- |
| Samsung 2018 (Tizen 4) | 🔁 variante |
| Fire TV | 🔥 Fire TV |
| IPTV Extreme | ⭐ prima scelta |

<details>
<summary>❓ Perché più playlist</summary>

Alcuni player non riproducono l'HLS cifrato (AES-128, non DRM) che la Rai usa per diversi canali; altri non riproducono il DASH. Ogni playlist usa lo stream migliore tra quelli che il suo dispositivo supporta.
</details>

> `iptv-it.m3u` è il vecchio URL: per ora uguale alla HLS, verrà rimosso.

## 🔢 Numerazione e guida

Numeri = LCN ufficiale del digitale terrestre ([MIMIT](https://www.mimit.gov.it/it/comunicazioni/televisione/fornitori-di-servizi-di-media-audiovisivi-fsma/banda-700-fsma-nazionali)). `tvg-id` = codici EPG di Smart IPTV.

## 🛠️ Modificare i canali

Le playlist sono generate da due file:

- [`channels.csv`](channels.csv): una riga per canale (numero, nome, logo, EPG);
- [`streams.csv`](streams.csv): uno o più stream per canale, in ordine di preferenza, con risoluzione e bitrate massimi dichiarati, cifratura e user-agent rifiutati.

```bash
python3 check.py --update   # prova tutti gli stream e aggiorna le misure
python3 build.py            # sceglie lo stream per ogni dispositivo e rigenera le playlist
python3 check.py            # verifica stream in uso e alternative
```

Uno stream non va su un dispositivo? Scrivi `samsung` o `firetv` nella colonna `non-va-su` e rilancia `build.py`: passa al successivo. Per provarli tutti sulla TV c'è [`iptv-it-test.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-test.m3u): una voce numerata per stream, con tipo, risoluzione massima e user-agent nel nome (`UA-TV` = quello del dispositivo).

La CI controlla ogni PR; ogni modifica ai canali crea una [release](../../releases) con il changelog.

## 🙏 Crediti

[Tundrak/IPTV-Italia](https://github.com/Tundrak/IPTV-Italia) · [pasq96/IPTV-Italia](https://github.com/pasq96/IPTV-Italia)

<sub>Il repository non ospita flussi video, solo link pubblici.</sub>

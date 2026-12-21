<div align="center">

# 📺 SmartIPTV-IT

Canali italiani in chiaro, testati su [Smart IPTV](https://siptv.app). Altri player potrebbero funzionare.

[![check](https://github.com/francio87/SmartIPTV-IT/actions/workflows/check.yml/badge.svg)](https://github.com/francio87/SmartIPTV-IT/actions/workflows/check.yml)
[![release](https://img.shields.io/github/v/release/francio87/SmartIPTV-IT?label=release)](../../releases/latest)
![LCN](https://img.shields.io/badge/numerazione-LCN%20ufficiale-green)

</div>

## 🚀 Playlist

| | Playlist | Quando |
| --- | --- | --- |
| ⭐ | [`iptv-it-hls.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls.m3u) | prima scelta, Rai fino a 1080p |
| 🔁 | [`iptv-it-dash-variant.m3u`](https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-dash-variant.m3u) | se Rai 2, 3, Premium, Gulp, Yoyo, Italiana, Sport o Radio 2 non partono |

Una non va? Prova l'altra.

| 📱 Dispositivo | Playlist |
| --- | --- |
| Samsung 2018 (Tizen 4) | 🔁 DASH |
| Fire TV | ⭐ HLS (vanno entrambe) |
| IPTV Extreme | ⭐ HLS |

<details>
<summary>❓ Perché due playlist</summary>

La Rai trasmette quegli 8 canali in HLS cifrato (AES-128, non DRM), che alcuni player non riproducono. La variante usa la versione DASH in chiaro della Rai, che però non tutti i player supportano e ha qualità fissa (720p/900p).
</details>

> `iptv-it.m3u` è il vecchio URL: per ora uguale alla HLS, verrà rimosso.

## 🔢 Numerazione e guida

Numeri = LCN ufficiale del digitale terrestre ([MIMIT](https://www.mimit.gov.it/it/comunicazioni/televisione/fornitori-di-servizi-di-media-audiovisivi-fsma/banda-700-fsma-nazionali)). `tvg-id` = codici EPG di Smart IPTV.

## 🛠️ Modificare i canali

Le playlist sono generate: si modifica solo [`channels.csv`](channels.csv) (una riga per canale), poi:

```bash
python3 build.py   # rigenera le playlist
python3 check.py   # verifica stream e file
```

La CI controlla ogni PR; ogni modifica ai canali crea una [release](../../releases) con il changelog.

## 🙏 Crediti

[Tundrak/IPTV-Italia](https://github.com/Tundrak/IPTV-Italia) · [pasq96/IPTV-Italia](https://github.com/pasq96/IPTV-Italia)

<sub>Il repository non ospita flussi video, solo link pubblici.</sub>

<div align="center">

# SmartIPTV-IT

Playlist IPTV italiana ottimizzata per [Smart IPTV](https://siptv.app).

[![Playlist](https://img.shields.io/badge/playlist-M3U-blue)](iptv-it-hls.m3u)
[![Country](https://img.shields.io/badge/country-IT-green)](iptv-it-hls.m3u)
[![Smart IPTV](https://img.shields.io/badge/player-Smart%20IPTV-orange)](https://siptv.app)

</div>

## Playlist

Due playlist con gli stessi canali, numeri e guida programmi. Cambia solo il formato di 8 canali Rai.

| Playlist | URL | Quando usarla |
| --- | --- | --- |
| **HLS** (consigliata) | `https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-hls.m3u` | prima scelta: qualita' migliore (Rai 2, Rai 3, Rai Sport fino a 1080p) |
| **DASH variant** | `https://raw.githubusercontent.com/francio87/SmartIPTV-IT/main/iptv-it-dash-variant.m3u` | se con la HLS i canali Rai sotto elencati non partono |

**Quale scegliere**

1. Prova la **HLS**.
2. Se Rai 2, Rai 3, Rai Premium, Rai Gulp, Rai Yoyo, Italiana, Rai Sport o Rai Radio 2 Visual non partono, usa la **DASH variant**.
3. Se con la DASH variant quei canali non partono, torna alla HLS: il tuo player non supporta il DASH.

| Dispositivo / player | Playlist |
| --- | --- |
| Smart IPTV su TV Samsung 2018 (Tizen 4) | DASH variant |
| Smart IPTV su Fire TV (es. Xiaomi F2) | entrambe funzionano: HLS per la qualita' migliore |
| IPTV Extreme (Android) | HLS (non riproduce il DASH) |

**Perche' due playlist**

- La Rai trasmette quegli 8 canali in HLS **cifrato** (AES-128 standard, non DRM). Molti player lo gestiscono, ma alcuni no (es. Smart IPTV sui Samsung 2018).
- Per gli stessi canali la Rai pubblica anche una versione **DASH non cifrata** (quella per i TV HbbTV), usata dalla DASH variant.
- Il DASH pero' non e' supportato da tutti i player (es. IPTV Extreme) e ha qualita' fissa: 900p per Rai 2, Rai 3, Rai Sport, Rai Gulp e Rai Yoyo, 720p per gli altri.
- Nessuna delle due funziona ovunque, quindi le pubblichiamo entrambe.

`iptv-it.m3u` e' il vecchio URL: per ora e' identico alla HLS e verra' rimosso, passa a `iptv-it-hls.m3u`.

Ogni modifica ai canali crea una [release](../../releases) con l'elenco dei canali aggiunti, rimossi e modificati
e le due playlist allegate.

La playlist raccoglie canali italiani in chiaro e stream live pubblici, organizzati per gruppo:

| Gruppo | Esempi |
| --- | --- |
| Rai | Rai 1, Rai 2, Rai News 24 |
| Mediaset | Canale 5, Italia 1, Iris |
| Discovery | NOVE, Real Time, DMAX |
| Sky | TV8, Cielo |
| Radio | RTL 102.5, Radio Italia TV |
| Altro | TV2000, QVC, Sportitalia |

Se preferisci una lista unica senza categorie, puoi disabilitare la divisione per gruppi durante il caricamento della playlist dal portale web di Smart IPTV.

## Metadata

Le entry sono curate per funzionare bene con Smart IPTV e includono, dove disponibili:

| Campo | Uso |
| --- | --- |
| `tvg-id` | identificativo EPG |
| `tvg-chno` | LCN ufficiale del digitale terrestre nazionale ([tabella MIMIT](https://www.mimit.gov.it/it/comunicazioni/televisione/fornitori-di-servizi-di-media-audiovisivi-fsma/banda-700-fsma-nazionali), riportata in [`channels.csv`](channels.csv)); per le radio con video si usa la LCN radio (7xx) |
| `tvg-logo` | logo del canale |
| `tvg-country` | paese |
| `tvg-language` | lingua |
| `group-title` | categoria nell'app |

## Uso

Carica la playlist dal portale ufficiale Smart IPTV (la playlist si imposta per singolo TV, tramite MAC):

```text
https://siptv.app/mylist/
```

Dopo un aggiornamento della playlist puo' essere necessario ricaricarla dall'app o riavviare Smart IPTV sul dispositivo.

## Modificare i canali

Le playlist sono **generate**: non modificarle a mano. L'unica sorgente e' [`channels.csv`](channels.csv),
una riga per canale:

| Colonna | Contenuto |
| --- | --- |
| `lcn` | numero canale (LCN ufficiale) |
| `tvg-id` | codice EPG di Smart IPTV |
| `name`, `group`, `logo` | nome, gruppo, logo |
| `user-agent` | user-agent per lo stream HLS (facoltativo) |
| `hls` | stream usato dalla playlist HLS |
| `dash` | stream DASH alternativo, usato dalla DASH variant (facoltativo) |
| `marchio`, `fonte` | nome ufficiale e tabella MIMIT da cui viene il numero |

Per aggiungere un canale si aggiunge una riga, per toglierlo la si cancella. Poi:

```bash
python3 build.py          # rigenera le playlist
python3 build.py --check  # verifica che siano allineate (lo fa anche la CI su ogni PR)
```

## Verifica canali

`check.py` controlla playlist e stream senza dipendenze (Python 3.8+, solo libreria standard):

```bash
python3 check.py              # report su stdout (HLS e DASH variant)
python3 check.py --offline    # solo controlli sui file, senza rete
python3 check.py --telegram   # notifica solo quando il report cambia
                              # (env TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)
python3 check.py --diff OLD NEW  # canali aggiunti/rimossi/modificati tra due playlist
python3 check.py --help       # opzioni
```

Segnala stream rotti, DRM, `tvg-chno`/`tvg-id`/URL duplicati, token in scadenza, DASH con DRM
e nuove tabelle LCN pubblicate dal MIMIT non ancora recepite.
Per evitare falsi positivi ritenta i canali falliti, usa `ffprobe` (se installato) come seconda verifica,
scarta il run se manca la rete o fallisce oltre meta' dei canali, e segnala un canale solo dopo
2 run consecutivi falliti (`--confirm`). Exit code: `0` ok, `1` problemi, `2` esito non affidabile.

## Note

La disponibilita' degli stream puo' cambiare nel tempo
Questo repository non ospita flussi video: contiene solo una playlist con URL remoti.

## Crediti

Gran parte del lavoro originale sui canali e sui loghi proviene dai progetti:

- [Tundrak/IPTV-Italia](https://github.com/Tundrak/IPTV-Italia)
- [pasq96/IPTV-Italia](https://github.com/pasq96/IPTV-Italia)

Crediti ai rispettivi autori.

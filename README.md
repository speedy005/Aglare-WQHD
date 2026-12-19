<div align="center">

![Aglare-WQHD – Cinematic Enigma2](speedy-aglare-wq.png)

# Aglare-WQHD

### Your receiver. Your style. Your cinema.

[![Enigma2](https://img.shields.io/badge/Platform-Enigma2-0e7490?style=for-the-badge)](https://github.com/speedy005/Aglare-WQHD)
![openATV 8.1](https://img.shields.io/badge/openATV-8.1-2563eb?style=for-the-badge)
![WQHD](https://img.shields.io/badge/WQHD-2560%20%C3%97%201440-7c3aed?style=for-the-badge)
![Python 3](https://img.shields.io/badge/Python-3-16a34a?style=for-the-badge)

**[🇩🇪 Deutsch](#deutsch) · [🇬🇧 English](#english)**

*Designed for the Enigma2 community · Maintained by speedy005*

</div>

---

## Deutsch

### 🎬 Dein Fernseher. Dein Kino.

**Aglare-WQHD** bringt eine detailreiche, moderne Oberfläche auf kompatible
Enigma2-Receiver. Der Skin kombiniert eine native WQHD-Skin-Auflösung von
**2560 × 1440 Pixeln** mit umfangreichen TV- und Medieninformationen, großen
Grafiken und individuellen Ansichten.

### ✨ Highlights

- **WQHD-Oberfläche:** optimierte Ansichten, Menüs und Grafiken für 2560 × 1440.
- **InfoBar:** Empfangsdaten, Senderinformationen sowie getrennte Audio- und Videobitraten.
- **Kino-Atmosphäre:** Poster, Backdrops, Logos und Filmbewertungen bei passenden Datenquellen.
- **EPG & Medien:** individuell gestaltete Programminformationen und Medienansichten.
- **Aglare-Plugin:** Anpassungen und Skin-Varianten direkt am Receiver.
- **WebUI:** ergänzende Konfiguration und Bildsuche mit eigenen Zugangsdaten.
- **Wetter & Mondphasen:** zusätzliche Informationen mit kompatiblen Erweiterungen.
- **Direktinstallation:** aktueller GitHub-Quellstand mit Dateiüberprüfung, Sicherung und Rollback.

### 🛠️ Verbesserungen für openATV 8.1

| Bereich | Verbesserung |
| --- | --- |
| WQHD & Skin | Veraltete Skin-Attribute bereinigt, Farbfehler und fehlende Widgets korrigiert |
| InfoBar | Getrennte Bitratenanzeige und gemeinsame interne Messung |
| Renderer | Sternbewertung, Mondphasendarstellung und Bildanzeige überarbeitet |
| WebUI | Doppelstart und Portwechsel beim Herunterfahren abgesichert |
| Grafiken | Optionale Grafikpfade und Ausweichdarstellung berücksichtigt |
| Installation | Direkte Übernahme der GitHub-Ordnerstruktur, kein separates Release erforderlich |

### 📋 Voraussetzungen

- Enigma2-Receiver mit **openATV 8.1**, WQHD-kompatibler Darstellung und Python 3.
- Internetverbindung, gültige CA-Zertifikate und ausreichend freier Speicherplatz.
- **[speedy_xtraEvent 7.7](https://github.com/speedy005/speedy_xtraEvent)** für die vorgesehenen Artwork-Funktionen.
- Die vom Installer geprüften Systemmodule, Schriften und das zur Receiver-Hardware passende `opbitrate`.
- Optionale Erweiterungen und persönliche API-Schlüssel für zusätzliche Funktionen.

Andere Images, Receiver oder fehlende Zusatzmodule können die verfügbaren Ansichten einschränken.
Vor einer Installation bitte eine vollständige Image-Sicherung anlegen.

### 🚀 Installation direkt von GitHub

Als Benutzer `root` per SSH oder Receiver-Terminal ausführen:

```sh
wget -O /tmp/installer.sh "https://raw.githubusercontent.com/speedy005/Aglare-WQHD/master/installer.sh" && sh /tmp/installer.sh --check
```

Dieser Aufruf lädt den Installer und prüft Quelle, Voraussetzungen und
Speicherplatz. Es werden keine Skin- oder Plugin-Dateien installiert.

Wenn die Vorprüfung erfolgreich ist:

```sh
sh /tmp/installer.sh
```

Die Installation mit **INSTALLIEREN** bestätigen. Der Installer erstellt
vor dem Austausch betroffener Dateien eine Sicherung. Ein GUI-Neustart erfolgt
nur nach Bestätigung mit **NEUSTART**. Anschließend den Skin bei Bedarf im
Skin-Auswahlmenü von Enigma2 auswählen.

> **Kein Release-Download erforderlich.** Der Installer bezieht den aktuellen
> Stand des Branches `master`, prüft den zugehörigen Git-Baum und übernimmt
> ausschließlich die freigegebenen Laufzeitpfade. Dazu nutzt er ein temporäres
> GitHub-Quellarchiv. Die Prüfung basiert auf HTTPS, Git-Objektprüfsummen und
> SHA256; sie ersetzt keine unabhängige Release-Signatur.

### 📁 Verzeichnisstruktur

```text
Aglare-WQHD/
├── installer.sh
├── speedy-aglare-wq.png
├── README.md
└── usr/
    ├── share/enigma2/
    │   └── Aglare-WQHD/
    └── lib/enigma2/python/
        ├── Plugins/Extensions/
        │   └── Aglare/
        └── Components/
            ├── Renderer/
            └── Converter/
```

Die Struktur unter `usr/` wird auf dem Receiver beibehalten. Nicht zum
Installationsumfang gehörende Repository-Dateien werden nicht installiert.

### 🛡️ Sicherung & Wiederherstellung

| Befehl | Funktion |
| --- | --- |
| `sh /tmp/installer.sh --verify` | GitHub-Quelldateien prüfen |
| `sh /tmp/installer.sh --check` | Voraussetzungen und Platz prüfen |
| `sh /tmp/installer.sh --list` | Verfügbare Sicherungen auflisten |
| `sh /tmp/installer.sh --rollback SICHERUNGS-ID` | Vorherigen Dateistand wiederherstellen |

Standard-Sicherungsverzeichnis: `/home/root/aglare-backups`.

Persönliche Enigma2-Einstellungen und Cache-Daten liegen außerhalb des
Installationsbereichs. Abweichende geschützte Dateien werden nicht unbemerkt
überschrieben; bei einer Unterbrechung kann die Sicherung zurückgespielt werden.

Ein GitHub-Update des Skins überschreibt nur vorgesehene Dateien. Alte,
nicht mehr im Repository enthaltene Dateien werden nicht pauschal gelöscht.

---

## English

### 🎬 Your television. Your cinema.

**Aglare-WQHD** gives compatible Enigma2 receivers a polished, detailed interface.
Designed around a native **2560 × 1440** skin resolution, it combines rich TV
and media information with large artwork and customizable views.

### ✨ Highlights

- **WQHD interface:** layouts, menus and artwork tailored to 2560 × 1440.
- **InfoBar:** reception details, channel information and separate audio/video bitrate displays.
- **Cinematic experience:** posters, backdrops, logos and movie ratings with compatible data sources.
- **EPG & media:** distinctive programme information and media layouts.
- **Aglare plugin:** customize the skin and its variants directly on your receiver.
- **WebUI:** additional configuration and artwork searches using your own credentials.
- **Weather & moon phases:** extra information through compatible extensions.
- **Repository installation:** current GitHub source tree with file verification, backups and rollback.

### 🛠️ Improvements for openATV 8.1

| Area | Improvement |
| --- | --- |
| WQHD & skin | Cleaned up obsolete skin attributes; corrected colors and missing widgets |
| InfoBar | Separate bitrate displays with a shared internal measurement |
| Renderers | Revised star ratings, moon phases and artwork display |
| WebUI | Safeguards against duplicate starts and pending port changes during shutdown |
| Graphics | Consideration for optional artwork paths and fallback layouts |
| Installation | Direct GitHub directory-tree installation; no separate release required |

### 📋 Requirements

- An Enigma2 receiver running **openATV 8.1**, with WQHD-compatible rendering and Python 3.
- Internet access, valid CA certificates and sufficient free storage space.
- **[speedy_xtraEvent 7.7](https://github.com/speedy005/speedy_xtraEvent)** for the intended artwork features.
- System modules, fonts and a hardware-compatible `opbitrate` as checked by the installer.
- Optional extensions and personal API keys for additional functionality.

Other images, receiver models and missing optional extensions may limit
available views. Always create a full image backup before installing.

### 🚀 Install directly from GitHub

Run as `root` using SSH or your receiver terminal:

```sh
wget -O /tmp/installer.sh "https://raw.githubusercontent.com/speedy005/Aglare-WQHD/master/installer.sh" && sh /tmp/installer.sh --check
```

This downloads the installer and checks the source, dependencies and available
storage. It does not install skin or plugin files.

If the checks succeed:

```sh
sh /tmp/installer.sh
```

Confirm with **INSTALLIEREN** (install). Existing affected files are backed
up before they are replaced. Confirm **NEUSTART** (restart) only when you want
to restart the Enigma2 GUI. Select Aglare-WQHD in the skin selection menu
if necessary.

> **No GitHub release required.** The installer resolves the current
> `master` commit, verifies the Git tree and installs only the approved
> runtime directories using a temporary GitHub source archive.
> Integrity is checked over HTTPS using Git object hashes and SHA256;
> this is not an independent release signature.

### 📁 File layout

The original `usr/` hierarchy shown above is preserved:

- Skin: `/usr/share/enigma2/Aglare-WQHD/`
- Plugin: `/usr/lib/enigma2/python/Plugins/Extensions/Aglare/`
- Renderers: `/usr/lib/enigma2/python/Components/Renderer/`
- Converters: `/usr/lib/enigma2/python/Components/Converter/`

Repository documentation and other non-runtime files are not installed.

### 🛡️ Backup & recovery

| Command | Purpose |
| --- | --- |
| `sh /tmp/installer.sh --verify` | Verify GitHub source files |
| `sh /tmp/installer.sh --check` | Check dependencies and available storage |
| `sh /tmp/installer.sh --list` | List available backups |
| `sh /tmp/installer.sh --rollback BACKUP-ID` | Restore the previous file state |

Default backup directory: `/home/root/aglare-backups`.

Personal Enigma2 settings and artwork caches are outside the installation
scope. Protected local changes are detected, and interrupted installations
can be recovered using the backup. Files removed from the repository are
not indiscriminately deleted from your receiver.

---

## 🤝 Credits & attribution / Danksagung

Thank you to the original Aglare authors, Enigma2 developers, skin and plugin
contributors, and all community testers.

WQHD adaptation, integration and maintenance by **[speedy005](https://github.com/speedy005)**.

**License / Lizenz:** Original copyright and attribution notices must be retained.
Third-party graphics, fonts, plugins, metadata and artwork remain subject to
their respective licenses and service terms. Distribution permissions must be
confirmed for those components; this document does not grant additional rights.

---

<div align="center">

**AGLARE-WQHD — Make every pixel count.**

*Made with passion for the Enigma2 community.*

[Repository](https://github.com/speedy005/Aglare-WQHD) · [Issues](https://github.com/speedy005/Aglare-WQHD/issues)

</div>

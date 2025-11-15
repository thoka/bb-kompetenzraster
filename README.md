# BB Kompetenzraster Scraper

Scrapy-basierter Scraper für alle Fächer vom Berlin-Brandenburg Bildungsserver mit rekursiver hierarchischer Datenstruktur und lokaler SQLite-Datenbank.

## Installation

1. Python 3.7+ erforderlich

2. Virtuelles Environment aktivieren (falls vorhanden):
```bash
source venv/bin/activate  # Linux/Mac
# oder
venv\Scripts\activate  # Windows
```

3. Abhängigkeiten installieren:
```bash
pip install -r requirements.txt
```

## Verwendung

### Scraper ausführen

```bash
scrapy crawl bildungsserver
```

### Datenbank

Die Daten werden in der SQLite-Datenbank `kompetenzraster.db` gespeichert.

### Datenbank-Struktur

- **`faecher`**: Fächer (Root-Ebene)
- **`knoten`**: Rekursive hierarchische Knoten mit Typ (`knoten`, `kompetenzstufe`, `inhalt`)

### Datenbank-Abfragen

Python-Beispiel:
```python
from database import Database

db = Database()
faecher = db.get_all_faecher()
for fach in faecher:
    print(f"{fach['name']}: {fach['url']}")
    root_knoten = db.get_root_knoten(fach['id'])
    print(f"  {len(root_knoten)} Root-Knoten")
```

SQL-Beispiel:
```sql
-- Alle Fächer mit Anzahl der Knoten
SELECT f.name, COUNT(k.id) as anzahl_knoten
FROM faecher f
LEFT JOIN knoten k ON f.id = k.fach_id
GROUP BY f.id, f.name;

-- Alle Kompetenzstufen eines Faches
SELECT k.name, k.niveau, k.beschreibung
FROM knoten k
JOIN faecher f ON k.fach_id = f.id
WHERE f.slug = 'physik' AND k.typ = 'kompetenzstufe';
```

## Projekt-Struktur

```
.
├── scraper/
│   ├── scraper/
│   │   ├── spiders/
│   │   │   └── bildungsserver_spider.py
│   │   ├── items.py
│   │   ├── pipelines.py
│   │   └── settings.py
│   └── scraper.cfg
├── database.py          # Datenbank-Hilfsfunktionen
├── requirements.txt
├── SPEZIFIKATION.md
└── README.md
```

## Konfiguration

Die Scrapy-Settings können in `scraper/scraper/settings.py` angepasst werden:

- `DOWNLOAD_DELAY`: Pause zwischen Requests (Standard: 1 Sekunde)
- `DB_PATH`: Pfad zur Datenbank-Datei (Standard: `kompetenzraster.db`)
- `LOG_LEVEL`: Logging-Level (Standard: `INFO`)

## Hinweise

- Der Scraper respektiert robots.txt und hat eingebaute Delays für server-freundliches Scraping
- Änderungen an der Webseiten-Struktur können Anpassungen am Spider erfordern
- Bitte beachten Sie die Nutzungsbedingungen des Bildungsservers

## Tests

Siehe `SPEZIFIKATION.md` für Test-Kriterien der ersten Extraktion.

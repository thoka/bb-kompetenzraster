# Spezifikation: BB Kompetenzraster Scraper

## Ziel

Scraping aller Fächer vom Berlin-Brandenburg Bildungsserver mit vollständiger Erfassung der hierarchischen Datenstruktur der Rahmenlehrpläne (RLP).

**Quelle:** https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/

## Hierarchische Datenstruktur

Die Daten folgen einer rekursiven Hierarchie unbestimmter Tiefe:

```
Fach
└── Knoten (rekursiv verschachtelt, beliebige Tiefe)
    └── ...
        ├── Kompetenzstufe (Blattknoten)
        └── Inhalt (Blattknoten)
```

### Beispiel

```
Physik
└── Kompetenzen und Standards
    └── Mit Fachwissen umgehen
        └── Struktur der Materie
            └── Eigenschaften von Stoffen und Körpern
                ├── D: Eigenschaften von Körpern und Stoffen beschreiben (Kompetenzstufe)
                │   URL: https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/einzelansicht-der-standards/1461?cHash=...
                └── E: Eigenschaften und Veränderungen von Stoffen und Körpern mithilfe von physikalischen Größen beschreiben (Kompetenzstufe)
                    URL: https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/einzelansicht-der-standards/1462?cHash=...
└── Inhalte
    └── (1) Thermisches Verhalten von Körpern (Inhalt)
        └── Themenbereiche der Physik
            └── Längenänderung fester Körper bei Temperaturänderung (qualitativ) (Inhalt)
```

### 1. Fach (Root-Ebene)

**Definition:** Ein Unterrichtsfach (z.B. Mathematik, Deutsch, Physik, Geschichte, etc.)

**Attribute:**
- `name` (string): Name des Faches, z.B. "Mathematik", "Deutsch", "Physik"
- `url` (string): URL zur Fach-Übersichtsseite
- `slug` (string): URL-Segment (z.B. "mathematik", "physik")
- `beschreibung` (string, optional): Kurzbeschreibung des Faches
- `stufe` (string, optional): Zielstufe (z.B. "Sekundarstufe I", "Gymnasiale Oberstufe")

**Beispiel:**
```json
{
  "name": "Physik",
  "url": "https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/physik",
  "slug": "physik",
  "stufe": "Sekundarstufe I"
}
```

### 2. Knoten (Rekursive Hierarchie)

**Definition:** Ein Knoten in der hierarchischen Struktur. Kann beliebig tief verschachtelt sein und entweder weitere Knoten enthalten oder ein Blattknoten (Kompetenzstufe oder Inhalt) sein.

**Attribute:**
- `fach_id` (int): Referenz zum übergeordneten Fach
- `parent_id` (int, nullable): Referenz zum übergeordneten Knoten (NULL für Root-Knoten eines Faches)
- `name` (string): Name/Titel des Knotens
- `typ` (string): 
  - `"knoten"`: Normale Zwischenebene (hat Kinder)
  - `"kompetenzstufe"`: Blattknoten mit Kompetenzstufe
  - `"inhalt"`: Blattknoten mit Inhalt
- `url` (string, optional): URL zur Knoten-Seite
- `niveau` (string, optional): Niveau-Kennzeichnung für Kompetenzstufen, z.B. "D", "E", "G", "M"
- `nummer` (string, optional): Nummer/Bezeichnung, z.B. "1", "(1)"
- `beschreibung` (text, optional): Beschreibung des Knotens
- `kriterien` (text, optional): Bewertungskriterien (für Kompetenzstufen)
- `beispiele` (text, optional): Beispielaufgaben oder -situationen (für Kompetenzstufen)
- `reihenfolge` (int, optional): Sortierreihenfolge unter Geschwister-Knoten
- `pfad` (string, optional): Vollständiger Pfad vom Fach bis zu diesem Knoten (für einfache Navigation)

**Beispiel - Zwischenknoten:**
```json
{
  "fach_id": 1,
  "parent_id": 2,
  "name": "Struktur der Materie",
  "typ": "knoten",
  "reihenfolge": 1
}
```

**Beispiel - Kompetenzstufe (Blattknoten):**
```json
{
  "fach_id": 1,
  "parent_id": 5,
  "name": "D: Eigenschaften von Körpern und Stoffen beschreiben",
  "typ": "kompetenzstufe",
  "niveau": "D",
  "url": "https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/einzelansicht-der-standards/1461?cHash=...",
  "beschreibung": "Eigenschaften von Körpern und Stoffen beschreiben",
  "kriterien": "Verwendung von Grundbegriffen",
  "reihenfolge": 1
}
```

**Beispiel - Inhalt (Blattknoten):**
```json
{
  "fach_id": 1,
  "parent_id": 8,
  "name": "(1) Thermisches Verhalten von Körpern",
  "typ": "inhalt",
  "nummer": "1",
  "beschreibung": "Thermisches Verhalten von Körpern",
  "reihenfolge": 1
}
```

## Datenbank-Schema

### Tabelle: `faecher`
```sql
CREATE TABLE faecher (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    beschreibung TEXT,
    stufe TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Tabelle: `knoten`
```sql
CREATE TABLE knoten (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fach_id INTEGER NOT NULL,
    parent_id INTEGER,
    name TEXT NOT NULL,
    typ TEXT NOT NULL CHECK(typ IN ('knoten', 'kompetenzstufe', 'inhalt')),
    url TEXT,
    niveau TEXT,
    nummer TEXT,
    beschreibung TEXT,
    kriterien TEXT,
    beispiele TEXT,
    reihenfolge INTEGER,
    pfad TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (fach_id) REFERENCES faecher(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES knoten(id) ON DELETE CASCADE
);
```

### Indizes
```sql
CREATE INDEX idx_knoten_fach_id ON knoten(fach_id);
CREATE INDEX idx_knoten_parent_id ON knoten(parent_id);
CREATE INDEX idx_knoten_typ ON knoten(typ);
CREATE INDEX idx_knoten_pfad ON knoten(pfad);
CREATE INDEX idx_faecher_slug ON faecher(slug);
```

## Scraping-Strategie

### Startpunkt
- URL: `https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/`
- Extrahiere alle Fächer-Links

### Für jedes Fach
1. Lade Fach-Übersichtsseite
2. Extrahiere Metadaten (Name, Beschreibung, Stufe) → speichere als `Fach`
3. Beginne rekursives Scraping der Knoten:
   - Identifiziere Root-Knoten (direkt unter Fach)
   - Für jeden Root-Knoten:
     - Rekursiv durchlaufe alle Kind-Knoten
     - Bestimme den Typ:
       - Wenn Knoten URL zu Detail-Seite hat und Niveau enthält → `typ = "kompetenzstufe"`
       - Wenn Knoten nummerierten Inhalt darstellt → `typ = "inhalt"`
       - Sonst → `typ = "knoten"`
     - Lade Detail-Seiten für Blattknoten (Kompetenzstufen/Inhalte)
     - Extrahiere Metadaten entsprechend dem Typ
     - Erstelle Pfad-String für einfache Navigation

### Rekursive Struktur-Erkennung

```
function scrape_knoten(parent_id, tiefe):
    - Identifiziere alle Kind-Elemente der aktuellen Seite
    - Für jedes Kind:
        - Bestimme Typ (knoten/kompetenzstufe/inhalt)
        - Erstelle Knoten-Eintrag
        - Wenn Typ = "knoten":
            - Folge Link zur Kind-Seite
            - Rekursiv: scrape_knoten(kind_id, tiefe + 1)
        - Wenn Typ = "kompetenzstufe" oder "inhalt":
            - Lade Detail-Seite (falls URL vorhanden)
            - Extrahiere Beschreibung, Kriterien, Beispiele
            - Speichere als Blattknoten
```

### Fallback-Strategien
- Falls separate Seiten nicht vorhanden: Versuche alle Informationen von der übergeordneten Seite zu extrahieren
- Verwende verschiedene Selektoren (CSS, XPath) für robustes Parsing
- Behandle fehlende Ebenen gracefully (springe über fehlende Knoten)
- Parse Niveau-Kennzeichnungen aus Namen (z.B. "D:", "E:" am Anfang)
- Erkenne nummerierte Inhalte durch Muster wie "(1)", "(2)" am Anfang
- Erkenne Blattknoten durch:
  - Vorhandensein von Detail-URL (für Kompetenzstufen)
  - Fehlen von Kind-Elementen
  - Typische Muster in Namen (Niveau-Kennzeichnungen, Nummerierungen)

## Technische Anforderungen

### Framework
- **Scrapy** für robustes Web Scraping
- **Item Pipeline** für Datenbank-Integration
- **Middleware** für Rate Limiting und Error Handling

### Datenvalidierung
- Pflichtfelder prüfen (z.B. `name`, `typ`, `fach_id` müssen vorhanden sein)
- URL-Validierung
- Zyklen-Prüfung in Hierarchie (parent_id darf nicht zu Nachfolger führen)
- Typ-Konsistenz: Blattknoten (kompetenzstufe/inhalt) dürfen keine Kinder haben

### Error Handling
- Logging aller Scraping-Fehler
- Fortsetzung bei fehlgeschlagenen Requests
- Retry-Mechanismus für temporäre Fehler
- Speicherung von Fehlschlägen zur späteren Analyse
- Maximale Rekursionstiefe verhindern (Fallback nach X Ebenen)

### Performance
- Parallele Requests (angemessen throttled)
- Caching bereits besuchter URLs
- Inkrementelles Scraping (nur neue/geänderte Daten)

## Ausgabe-Formate

### Primär
- SQLite-Datenbank (siehe Schema oben)

### Optional
- JSON-Export pro Fach (mit vollständiger Baumstruktur)
- CSV-Export für Analysen
- SQL-Dump für Migration

## Datenqualität

### Validierungsregeln
- Keine leeren `name` Felder
- URLs müssen gültig sein und zur Domain gehören
- `parent_id` muss auf existierenden Knoten verweisen oder NULL sein
- Blattknoten (typ = "kompetenzstufe" oder "inhalt") sollten Detail-Informationen haben

### Datenbereinigung
- Trim Whitespace
- Normalisierung von Zeilenumbrüchen
- Entfernung von HTML-Tags aus Text-Feldern (falls vorhanden)
- Normalisierung von Niveau-Bezeichnungen
- Pfad-Generierung: Automatische Erstellung des `pfad`-Feldes basierend auf Hierarchie

## Test-Kriterien für erste Extraktion

### 1. Mindestanforderungen (Must-Have)

#### 1.1 Fächer-Ebene
- [ ] **Mindestens 1 Fach** wurde erfolgreich extrahiert
- [ ] Jedes Fach hat `name`, `slug`, `url` (Pflichtfelder)
- [ ] Alle Fächer-URLs sind gültig und gehören zur Domain `bildungsserver.berlin-brandenburg.de`
- [ ] Keine doppelten Fächer (unique constraint auf `slug`)

#### 1.2 Knoten-Struktur
- [ ] **Mindestens 1 Root-Knoten** pro Fach (parent_id = NULL)
- [ ] Jeder Knoten hat `name`, `typ`, `fach_id` (Pflichtfelder)
- [ ] Typ-Werte sind korrekt: `'knoten'`, `'kompetenzstufe'` oder `'inhalt'`
- [ ] Alle `parent_id` verweisen auf existierende Knoten oder sind NULL
- [ ] Keine Zyklen in der Hierarchie (parent_id-Kette darf nicht zu sich selbst führen)

#### 1.3 Blattknoten-Erkennung
- [ ] **Mindestens 1 Kompetenzstufe** wurde erkannt (typ = 'kompetenzstufe')
- [ ] **Mindestens 1 Inhalt** wurde erkannt (typ = 'inhalt')
- [ ] Kompetenzstufen haben `niveau` Feld (z.B. "D", "E", "G", "M")
- [ ] Kompetenzstufen haben `url` zur Detail-Seite
- [ ] Inhalte haben oft `nummer` Feld (z.B. "1", "(1)")

### 2. Datenqualität (Quality Checks)

#### 2.1 Hierarchie-Integrität
- [ ] Maximale Rekursionstiefe > 2 (zeigt erfolgreiche Rekursion)
- [ ] Alle Root-Knoten gehören zu existierenden Fächern
- [ ] Alle Kinder-Knoten haben gültige parent_id
- [ ] Pfad-Feld ist für alle Knoten vorhanden und zeigt vollständigen Pfad

#### 2.2 Typ-Konsistenz
- [ ] Blattknoten (typ = 'kompetenzstufe' oder 'inhalt') haben keine Kinder in der Datenbank
- [ ] Kompetenzstufen enthalten Niveau-Kennzeichnung im Namen oder separatem Feld
- [ ] Inhalte enthalten oft Nummerierungen oder spezielle Formatierung

#### 2.3 Vollständigkeit der Metadaten
- [ ] Mindestens 50% der Kompetenzstufen haben `beschreibung`
- [ ] Mindestens 30% der Kompetenzstufen haben `kriterien` oder `beispiele`
- [ ] Mindestens 40% der Inhalte haben `beschreibung`
- [ ] URLs sind vollständig (keine relativen Pfade, enthalten Domain)

### 3. Beispiel-Validierung (Sanity Checks)

Für das **Beispiel "Physik"**:

#### 3.1 Fach "Physik"
- [ ] Fach existiert mit `name = "Physik"` und `slug = "physik"`
- [ ] URL entspricht: `https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/physik`

#### 3.2 Kompetenzen-Pfad (Beispiel)
- [ ] Root-Knoten "Kompetenzen und Standards" existiert
- [ ] Knoten "Mit Fachwissen umgehen" existiert
- [ ] Knoten "Struktur der Materie" existiert
- [ ] Knoten "Eigenschaften von Stoffen und Körpern" existiert
- [ ] Kompetenzstufe "D: Eigenschaften von Körpern und Stoffen beschreiben" existiert
  - [ ] Mit `niveau = "D"`
  - [ ] Mit `url` zur Detail-Seite
- [ ] Kompetenzstufe "E: Eigenschaften und Veränderungen von Stoffen und Körpern..." existiert
  - [ ] Mit `niveau = "E"`

#### 3.3 Inhalte-Pfad (Beispiel)
- [ ] Root-Knoten "Inhalte" existiert
- [ ] Inhalt "(1) Thermisches Verhalten von Körpern" existiert
  - [ ] Mit `typ = "inhalt"`
  - [ ] Mit `nummer = "1"` oder `"(1)"`

### 4. Metriken (Quantitative Tests)

#### 4.1 Extraktions-Statistiken
- [ ] **Anzahl Fächer** ≥ 5 (zeigt erfolgreiches Scraping mehrerer Fächer)
- [ ] **Anzahl Knoten gesamt** ≥ 100 (zeigt vollständige Extraktion)
- [ ] **Anzahl Kompetenzstufen** ≥ 20 (zeigt erfolgreiche Blattknoten-Erkennung)
- [ ] **Anzahl Inhalte** ≥ 10 (zeigt erfolgreiche Inhalts-Extraktion)
- [ ] **Durchschnittliche Tiefe** ≥ 3 (zeigt erfolgreiche Rekursion)

#### 4.2 Vollständigkeits-Quote
- [ ] **URL-Vollständigkeit**: ≥ 80% der Knoten haben `url`
- [ ] **Beschreibungs-Vollständigkeit**: ≥ 40% der Blattknoten haben `beschreibung`
- [ ] **Pfad-Vollständigkeit**: 100% der Knoten haben `pfad`

#### 4.3 Fehler-Quote
- [ ] **Fehlerrate < 5%**: Weniger als 5% der Requests schlagen fehl
- [ ] **Duplikate < 1%**: Weniger als 1% doppelter Knoten (gleicher Name + parent_id)

### 5. Struktur-Tests (SQL-Queries)

#### 5.1 Hierarchie-Tests
```sql
-- Alle Root-Knoten (parent_id = NULL)
SELECT COUNT(*) FROM knoten WHERE parent_id IS NULL;
-- Erwartung: Mindestens 1 pro Fach

-- Blattknoten (keine Kinder)
SELECT k1.id, k1.name, k1.typ 
FROM knoten k1 
LEFT JOIN knoten k2 ON k2.parent_id = k1.id 
WHERE k2.id IS NULL;
-- Erwartung: Alle haben typ = 'kompetenzstufe' oder 'inhalt'

-- Maximale Tiefe
WITH RECURSIVE depth AS (
    SELECT id, parent_id, 1 as level FROM knoten WHERE parent_id IS NULL
    UNION ALL
    SELECT k.id, k.parent_id, d.level + 1 
    FROM knoten k 
    INNER JOIN depth d ON k.parent_id = d.id
)
SELECT MAX(level) as max_tiefe FROM depth;
-- Erwartung: >= 3
```

#### 5.2 Konsistenz-Tests
```sql
-- Knoten ohne gültiges Fach
SELECT COUNT(*) FROM knoten k 
LEFT JOIN faecher f ON k.fach_id = f.id 
WHERE f.id IS NULL;
-- Erwartung: 0

-- Ungültige parent_id Referenzen
SELECT COUNT(*) FROM knoten k1
LEFT JOIN knoten k2 ON k1.parent_id = k2.id
WHERE k1.parent_id IS NOT NULL AND k2.id IS NULL;
-- Erwartung: 0

-- Zyklen-Prüfung (vereinfacht: Knoten der sich selbst als Parent hat)
SELECT COUNT(*) FROM knoten WHERE id = parent_id;
-- Erwartung: 0
```

### 6. Beispiel-Validierungs-Script

```python
def test_extraction_example_physik(db):
    """Validiert das Physik-Beispiel aus der Spezifikation."""
    
    # Fach prüfen
    physik = db.execute("SELECT * FROM faecher WHERE slug = 'physik'").fetchone()
    assert physik is not None, "Fach 'Physik' fehlt"
    assert "physik" in physik['url'].lower()
    
    # Kompetenzen-Pfad prüfen
    kompetenzen = db.execute(
        "SELECT * FROM knoten WHERE name LIKE '%Kompetenzen%' AND fach_id = ?",
        (physik['id'],)
    ).fetchone()
    assert kompetenzen is not None, "Kompetenzen-Knoten fehlt"
    
    # Kompetenzstufe D prüfen
    kompetenzstufe_d = db.execute(
        "SELECT * FROM knoten WHERE name LIKE 'D:%' AND fach_id = ?",
        (physik['id'],)
    ).fetchone()
    assert kompetenzstufe_d is not None, "Kompetenzstufe D fehlt"
    assert kompetenzstufe_d['niveau'] == 'D', "Niveau nicht korrekt extrahiert"
    assert kompetenzstufe_d['typ'] == 'kompetenzstufe', "Typ nicht korrekt"
    assert kompetenzstufe_d['url'], "URL fehlt"
    
    # Inhalt prüfen
    inhalt_1 = db.execute(
        "SELECT * FROM knoten WHERE name LIKE '%(1)%' AND fach_id = ?",
        (physik['id'],)
    ).fetchone()
    assert inhalt_1 is not None, "Inhalt (1) fehlt"
    assert inhalt_1['typ'] == 'inhalt', "Typ nicht korrekt"
```

### 7. Akzeptanz-Kriterien (Go/No-Go)

**Go-Kriterien (Test erfolgreich):**
- ✅ Mindestens 5 Fächer extrahiert
- ✅ Mindestens 100 Knoten gesamt
- ✅ Mindestens 20 Kompetenzstufen
- ✅ Mindestens 10 Inhalte
- ✅ Durchschnittliche Tiefe ≥ 3
- ✅ Beispiel "Physik" komplett vorhanden
- ✅ Fehlerrate < 5%
- ✅ Keine Hierarchie-Zyklen
- ✅ Alle Pflichtfelder vorhanden

**No-Go-Kriterien (Test fehlgeschlagen):**
- ❌ Weniger als 3 Fächer extrahiert
- ❌ Keine Kompetenzstufen erkannt
- ❌ Keine Inhalte erkannt
- ❌ Fehlerrate > 10%
- ❌ Hierarchie-Zyklen vorhanden
- ❌ Mehr als 5% fehlende Pflichtfelder

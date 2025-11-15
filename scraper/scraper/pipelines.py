"""Pipeline für Datenbank-Integration und YAML-Export."""

import sqlite3
import logging
import os
import yaml
from collections import defaultdict
from itemadapter import ItemAdapter
from scrapy.utils.project import get_project_settings

logger = logging.getLogger(__name__)


class DatabasePipeline:
    """Pipeline zum Speichern von Items in SQLite-Datenbank."""

    def __init__(self):
        self.settings = get_project_settings()
        self.db_path = self.settings.get("DB_PATH", "kompetenzraster.db")
        self.conn = None
        self.fach_cache = {}  # Cache für Fach-Namen zu IDs
        self.knoten_cache = {}  # Cache für Knoten-Pfade zu IDs

    def open_spider(self, spider):
        """Wird beim Start des Spiders aufgerufen."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self._load_caches()

    def close_spider(self, spider):
        """Wird beim Beenden des Spiders aufgerufen."""
        if self.conn:
            self.conn.close()
            logger.info("Datenbank-Verbindung geschlossen")

    def _create_tables(self):
        """Erstellt die Datenbank-Tabellen falls sie nicht existieren."""
        cursor = self.conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS faecher (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                slug TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL,
                beschreibung TEXT,
                stufe TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knoten (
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
            )
        """)

        # Indizes
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_knoten_fach_id ON knoten(fach_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_knoten_parent_id ON knoten(parent_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_knoten_typ ON knoten(typ)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_knoten_pfad ON knoten(pfad)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_faecher_slug ON faecher(slug)
        """)

        self.conn.commit()
        logger.info("Datenbank-Tabellen erstellt/überprüft")

    def _load_caches(self):
        """Lädt Caches für schnelle Lookups."""
        cursor = self.conn.cursor()

        # Fach-Cache: name -> id
        cursor.execute("SELECT id, name FROM faecher")
        for row in cursor.fetchall():
            self.fach_cache[row["name"]] = row["id"]

        # Knoten-Cache: (fach_name, pfad) -> id
        cursor.execute("""
            SELECT k.id, f.name as fach_name, k.pfad 
            FROM knoten k 
            JOIN faecher f ON k.fach_id = f.id
            WHERE k.pfad IS NOT NULL
        """)
        for row in cursor.fetchall():
            key = (row["fach_name"], row["pfad"])
            self.knoten_cache[key] = row["id"]

        logger.info(f"Caches geladen: {len(self.fach_cache)} Fächer, {len(self.knoten_cache)} Knoten")

    def process_item(self, item, spider):
        """Verarbeitet ein Item und speichert es in der Datenbank."""
        adapter = ItemAdapter(item)

        if adapter.get("name") and adapter.get("slug"):  # FachItem
            return self._process_fach(adapter)
        elif adapter.get("fach_name") and adapter.get("name"):  # KnotenItem
            return self._process_knoten(adapter)
        else:
            logger.warning(f"Unbekanntes Item-Typ: {adapter}")
            return item

    def _process_fach(self, adapter):
        """Verarbeitet ein FachItem."""
        cursor = self.conn.cursor()

        name = adapter.get("name")
        slug = adapter.get("slug")
        url = adapter.get("url")
        beschreibung = adapter.get("beschreibung")
        stufe = adapter.get("stufe")

        try:
            cursor.execute("""
                INSERT OR REPLACE INTO faecher (name, slug, url, beschreibung, stufe, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (name, slug, url, beschreibung, stufe))
            self.conn.commit()

            # Aktualisiere Cache
            cursor.execute("SELECT id FROM faecher WHERE name = ?", (name,))
            row = cursor.fetchone()
            if row:
                self.fach_cache[name] = row["id"]

            logger.info(f"Fach gespeichert: {name} (ID: {self.fach_cache.get(name)})")
        except sqlite3.Error as e:
            logger.error(f"Fehler beim Speichern von Fach {name}: {e}")
            self.conn.rollback()

        return adapter

    def _process_knoten(self, adapter):
        """Verarbeitet ein KnotenItem."""
        cursor = self.conn.cursor()

        fach_name = adapter.get("fach_name")
        parent_name = adapter.get("parent_name")
        name = adapter.get("name")
        typ = adapter.get("typ", "knoten")
        url = adapter.get("url")
        niveau = adapter.get("niveau")
        nummer = adapter.get("nummer")
        beschreibung = adapter.get("beschreibung")
        kriterien = adapter.get("kriterien")
        beispiele = adapter.get("beispiele")
        reihenfolge = adapter.get("reihenfolge")
        pfad = adapter.get("pfad")

        # Hole Fach-ID
        fach_id = self.fach_cache.get(fach_name)
        if not fach_id:
            logger.warning(f"Fach '{fach_name}' nicht gefunden für Knoten '{name}'")
            return adapter

        # Hole Parent-ID (falls vorhanden)
        parent_id = None
        if parent_name and pfad:
            # Versuche Parent über Pfad zu finden
            parent_pfad = "/".join(pfad.split("/")[:-1]) if "/" in pfad else None
            if parent_pfad:
                parent_key = (fach_name, parent_pfad)
                parent_id = self.knoten_cache.get(parent_key)

        try:
            cursor.execute("""
                INSERT INTO knoten (
                    fach_id, parent_id, name, typ, url, niveau, nummer,
                    beschreibung, kriterien, beispiele, reihenfolge, pfad
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fach_id, parent_id, name, typ, url, niveau, nummer,
                beschreibung, kriterien, beispiele, reihenfolge, pfad
            ))
            self.conn.commit()

            # Aktualisiere Cache
            knoten_id = cursor.lastrowid
            if pfad:
                key = (fach_name, pfad)
                self.knoten_cache[key] = knoten_id

            logger.debug(f"Knoten gespeichert: {name} (Typ: {typ}, ID: {knoten_id})")
            logger.info(f"  -> Knoten in DB: {name[:50]}... (Typ: {typ}, fach_id: {fach_id}, parent_id: {parent_id})")
        except sqlite3.Error as e:
            logger.error(f"Fehler beim Speichern von Knoten {name}: {e}")
            self.conn.rollback()

        return adapter


class YamlExportPipeline:
    """Pipeline zum Exportieren von Fächer-Daten in YAML-Dateien."""

    def __init__(self):
        self.settings = get_project_settings()
        self.db_path = self.settings.get("DB_PATH", "kompetenzraster.db")
        self.output_dir = self.settings.get("YAML_OUTPUT_DIR", "exports")
        self.fach_data = defaultdict(lambda: {
            "fach": {},
            "knoten": []
        })

    def open_spider(self, spider):
        """Wird beim Start des Spiders aufgerufen."""
        # Erstelle Output-Verzeichnis falls nicht vorhanden
        os.makedirs(self.output_dir, exist_ok=True)
        logger.info(f"YAML-Export-Pipeline aktiviert. Output-Verzeichnis: {self.output_dir}")

    def close_spider(self, spider):
        """Wird beim Beenden des Spiders aufgerufen - exportiert alle Daten."""
        self._export_all_faecher()

    def process_item(self, item, spider):
        """Sammelt Items für späteren Export - wird beim close_spider exportiert."""
        # Items werden direkt in close_spider aus der DB exportiert
        # Hier nur pass-through
        return item

    def _export_all_faecher(self):
        """Exportiert alle Fächer-Daten in YAML-Dateien."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Hole alle Fächer
        cursor.execute("SELECT * FROM faecher ORDER BY name")
        faecher = cursor.fetchall()

        for fach_row in faecher:
            fach_name = fach_row["name"]
            slug = fach_row["slug"]

            # Hole alle Knoten für dieses Fach
            cursor.execute("""
                SELECT * FROM knoten
                WHERE fach_id = ?
                ORDER BY reihenfolge, id
            """, (fach_row["id"],))
            knoten_rows = cursor.fetchall()

            # Baue hierarchische Struktur
            knoten_dict = {}
            knoten_by_id = {}
            root_knoten = []

            # Erstelle Dictionary mit allen Knoten
            for knoten in knoten_rows:
                knoten_dict[knoten["id"]] = {
                    "id": knoten["id"],
                    "name": knoten["name"],
                    "typ": knoten["typ"],
                    "url": knoten["url"],
                    "niveau": knoten["niveau"],
                    "nummer": knoten["nummer"],
                    "beschreibung": knoten["beschreibung"],
                    "kriterien": knoten["kriterien"],
                    "beispiele": knoten["beispiele"],
                    "reihenfolge": knoten["reihenfolge"],
                    "pfad": knoten["pfad"],
                    "kinder": []
                }
                knoten_by_id[knoten["id"]] = knoten_dict[knoten["id"]]

            # Baue Hierarchie
            for knoten in knoten_rows:
                knoten_obj = knoten_dict[knoten["id"]]
                if knoten["parent_id"]:
                    parent_obj = knoten_dict.get(knoten["parent_id"])
                    if parent_obj:
                        parent_obj["kinder"].append(knoten_obj)
                    else:
                        root_knoten.append(knoten_obj)
                else:
                    root_knoten.append(knoten_obj)

            # Sortiere Root-Knoten und Kinder nach Reihenfolge
            def sort_knoten(knoten_list):
                knoten_list.sort(key=lambda k: (k["reihenfolge"] or 999999, k["name"]))
                for k in knoten_list:
                    if k["kinder"]:
                        sort_knoten(k["kinder"])

            sort_knoten(root_knoten)

            # Erstelle YAML-Struktur
            yaml_data = {
                "fach": {
                    "name": fach_row["name"],
                    "slug": fach_row["slug"],
                    "url": fach_row["url"],
                    "beschreibung": fach_row["beschreibung"],
                    "stufe": fach_row["stufe"],
                    "created_at": fach_row["created_at"],
                    "updated_at": fach_row["updated_at"]
                },
                "struktur": root_knoten
            }

            # Entferne None-Werte für sauberes YAML
            def clean_dict(d):
                if isinstance(d, dict):
                    return {k: clean_dict(v) for k, v in d.items() if v is not None}
                elif isinstance(d, list):
                    return [clean_dict(item) for item in d]
                else:
                    return d

            yaml_data = clean_dict(yaml_data)

            # Schreibe YAML-Datei
            yaml_file = os.path.join(self.output_dir, f"{slug}.yaml")
            with open(yaml_file, 'w', encoding='utf-8') as f:
                yaml.dump(yaml_data, f, allow_unicode=True, default_flow_style=False, sort_keys=False, indent=2)

            logger.info(f"YAML exportiert: {yaml_file} ({len(root_knoten)} Root-Knoten, {len(knoten_rows)} Knoten gesamt)")

        conn.close()

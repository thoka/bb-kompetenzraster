"""SQLite-Datenbank-Modul für BB Kompetenzraster (gemäß Spezifikation)."""

import sqlite3
import logging
from typing import Optional, List, Dict
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class Database:
    """Verwaltung der SQLite-Datenbank für gescrapte Fächer-Daten."""

    def __init__(self, db_path: str = "kompetenzraster.db"):
        """Initialisiert die Datenbank-Verbindung."""
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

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
        indices = [
            "CREATE INDEX IF NOT EXISTS idx_knoten_fach_id ON knoten(fach_id)",
            "CREATE INDEX IF NOT EXISTS idx_knoten_parent_id ON knoten(parent_id)",
            "CREATE INDEX IF NOT EXISTS idx_knoten_typ ON knoten(typ)",
            "CREATE INDEX IF NOT EXISTS idx_knoten_pfad ON knoten(pfad)",
            "CREATE INDEX IF NOT EXISTS idx_faecher_slug ON faecher(slug)",
        ]

        for index_sql in indices:
            cursor.execute(index_sql)

        self.conn.commit()
        logger.info("Datenbank-Tabellen erstellt/überprüft")

    def add_fach(self, name: str, slug: str, url: str, beschreibung: Optional[str] = None,
                 stufe: Optional[str] = None) -> Optional[int]:
        """Fügt ein neues Fach hinzu oder gibt die ID zurück falls es bereits existiert."""
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO faecher (name, slug, url, beschreibung, stufe, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (name, slug, url, beschreibung, stufe))
            self.conn.commit()
            cursor.execute("SELECT id FROM faecher WHERE name = ?", (name,))
            row = cursor.fetchone()
            if row:
                fach_id = row[0]
                logger.info(f"Fach hinzugefügt: {name} (ID: {fach_id})")
                return fach_id
            return None
        except sqlite3.IntegrityError as e:
            logger.debug(f"Fach existiert bereits: {name} - {e}")
            cursor.execute("SELECT id FROM faecher WHERE name = ?", (name,))
            row = cursor.fetchone()
            return row[0] if row else None

    def add_knoten(self, fach_id: int, parent_id: Optional[int], name: str, typ: str,
                   url: Optional[str] = None, niveau: Optional[str] = None,
                   nummer: Optional[str] = None, beschreibung: Optional[str] = None,
                   kriterien: Optional[str] = None, beispiele: Optional[str] = None,
                   reihenfolge: Optional[int] = None, pfad: Optional[str] = None) -> Optional[int]:
        """Fügt einen Knoten hinzu."""
        cursor = self.conn.cursor()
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
            knoten_id = cursor.lastrowid
            logger.debug(f"Knoten hinzugefügt: {name} (Typ: {typ}, ID: {knoten_id})")
            return knoten_id
        except sqlite3.Error as e:
            logger.error(f"Fehler beim Hinzufügen von Knoten {name}: {e}")
            self.conn.rollback()
            return None

    def get_fach_by_slug(self, slug: str) -> Optional[Dict]:
        """Gibt ein Fach anhand des Slugs zurück."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM faecher WHERE slug = ?", (slug,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_fach_by_name(self, name: str) -> Optional[Dict]:
        """Gibt ein Fach anhand des Namens zurück."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM faecher WHERE name = ?", (name,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_all_faecher(self) -> List[Dict]:
        """Gibt alle Fächer zurück."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM faecher ORDER BY name")
        return [dict(row) for row in cursor.fetchall()]

    def get_knoten_by_pfad(self, fach_id: int, pfad: str) -> Optional[Dict]:
        """Gibt einen Knoten anhand des Pfads zurück."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM knoten WHERE fach_id = ? AND pfad = ?", (fach_id, pfad))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_root_knoten(self, fach_id: int) -> List[Dict]:
        """Gibt alle Root-Knoten eines Faches zurück."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM knoten 
            WHERE fach_id = ? AND parent_id IS NULL 
            ORDER BY reihenfolge, name
        """, (fach_id,))
        return [dict(row) for row in cursor.fetchall()]

    def get_kinder_knoten(self, parent_id: int) -> List[Dict]:
        """Gibt alle Kinder eines Knotens zurück."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM knoten 
            WHERE parent_id = ? 
            ORDER BY reihenfolge, name
        """, (parent_id,))
        return [dict(row) for row in cursor.fetchall()]

    def close(self):
        """Schließt die Datenbank-Verbindung."""
        self.conn.close()
        logger.info("Datenbank-Verbindung geschlossen")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

#!/usr/bin/env python3
"""Script zum Exportieren der Physik-Daten in YAML."""

import sqlite3
import yaml
import os
from collections import defaultdict

DB_PATH = "kompetenzraster.db"
OUTPUT_DIR = "exports"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "physik.yaml")


def export_fach_to_yaml(fach_name, db_path, output_file):
    """Exportiert ein Fach in YAML-Format."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Hole Fach
    cursor.execute("SELECT * FROM faecher WHERE name = ?", (fach_name,))
    fach_row = cursor.fetchone()

    if not fach_row:
        print(f"Fach '{fach_name}' nicht gefunden in Datenbank!")
        conn.close()
        return False

    print(f"Exportiere Fach: {fach_name}")

    # Hole alle Knoten für dieses Fach
    cursor.execute("""
        SELECT * FROM knoten
        WHERE fach_id = ?
        ORDER BY reihenfolge, id
    """, (fach_row["id"],))
    knoten_rows = cursor.fetchall()

    print(f"  Gefundene Knoten: {len(knoten_rows)}")

    # Baue hierarchische Struktur
    knoten_dict = {}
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

    # Sortiere nach Reihenfolge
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

    # Entferne None-Werte
    def clean_dict(d):
        if isinstance(d, dict):
            return {k: clean_dict(v) for k, v in d.items() if v is not None}
        elif isinstance(d, list):
            return [clean_dict(item) for item in d]
        else:
            return d

    yaml_data = clean_dict(yaml_data)

    # Schreibe YAML-Datei
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        yaml.dump(yaml_data, f, allow_unicode=True, default_flow_style=False, sort_keys=False, indent=2)

    print(f"✓ YAML exportiert: {output_file}")
    print(f"  - Root-Knoten: {len(root_knoten)}")
    print(f"  - Gesamt Knoten: {len(knoten_rows)}")

    # Zeige Statistiken
    typ_count = defaultdict(int)
    for knoten in knoten_rows:
        typ_count[knoten["typ"]] += 1

    print(f"  - Typ-Verteilung:")
    for typ, count in sorted(typ_count.items()):
        print(f"    * {typ}: {count}")

    conn.close()
    return True


if __name__ == "__main__":
    export_fach_to_yaml("Physik", DB_PATH, OUTPUT_FILE)


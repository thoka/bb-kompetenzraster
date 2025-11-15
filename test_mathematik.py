#!/usr/bin/env python3
"""Script zum Testen des Scrapers für Mathematik."""

import subprocess
import sys
import os

os.chdir("/home/toka/dv/bb-kompetenzraster")

print("="*70)
print("Test: Scraper für Mathematik")
print("="*70)

# Teste mit test_faecher_spider aber filtere nur Mathematik
print("\n1. Starte Scraper für Mathematik...")
print("   (Scraper holt alle Fächer, aber wir fokussieren auf Mathematik)")

result = subprocess.run(
    [
        "scrapy", "crawl", "test_faecher",
        "-s", "LOG_LEVEL=INFO",
        "-s", "DOWNLOAD_DELAY=0.3"
    ],
    capture_output=True,
    text=True,
    timeout=180
)

# Zeige nur Mathematik-relevante Ausgaben
print("\n2. Mathematik-relevante Ausgaben:")
lines = result.stdout.split('\n')
mathematik_lines = []
for line in lines:
    if 'Mathematik' in line or 'mathematik' in line.lower():
        mathematik_lines.append(line)

if mathematik_lines:
    for line in mathematik_lines[:30]:
        print(f"  {line}")
else:
    print("  Keine Mathematik-Ausgaben gefunden")

# Prüfe Datenbank
print("\n3. Prüfe Datenbank auf Mathematik-Daten...")
import sqlite3

conn = sqlite3.connect("kompetenzraster.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Hole Mathematik-Fach
cursor.execute("SELECT * FROM faecher WHERE name = 'Mathematik'")
fach = cursor.fetchone()

if fach:
    print(f"  ✓ Fach gefunden: {fach['name']} (ID: {fach['id']})")
    print(f"    URL: {fach['url']}")
    
    # Hole Knoten
    cursor.execute("SELECT COUNT(*) as anzahl, typ FROM knoten WHERE fach_id = ? GROUP BY typ", (fach['id'],))
    knoten_stats = cursor.fetchall()
    
    print(f"\n  Knoten-Statistik:")
    gesamt = 0
    for stat in knoten_stats:
        print(f"    - {stat['typ']}: {stat['anzahl']}")
        gesamt += stat['anzahl']
    print(f"    Gesamt: {gesamt} Knoten")
    
    # Zeige Root-Knoten
    cursor.execute("SELECT * FROM knoten WHERE fach_id = ? AND parent_id IS NULL ORDER BY reihenfolge LIMIT 10", (fach['id'],))
    root_knoten = cursor.fetchall()
    
    print(f"\n  Root-Knoten (erste 10):")
    for knoten in root_knoten:
        print(f"    - {knoten['name']} (Typ: {knoten['typ']}, Pfad: {knoten['pfad']})")
    
    # Exportiere in YAML
    print(f"\n4. Exportiere Mathematik in YAML...")
    sys.path.insert(0, os.getcwd())
    from export_physik import export_fach_to_yaml
    
    output_file = os.path.join("exports", "mathematik.yaml")
    if export_fach_to_yaml("Mathematik", "kompetenzraster.db", output_file):
        print(f"  ✓ YAML exportiert: {output_file}")
else:
    print("  ✗ Mathematik-Fach nicht in Datenbank gefunden!")

conn.close()

print("\n" + "="*70)
print("Test abgeschlossen")
print("="*70)


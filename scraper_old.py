"""Haupt-Scraper für BB Kompetenzraster - Extrahiert alle Fächer-Daten."""

import requests
from bs4 import BeautifulSoup
import logging
import time
from typing import Optional, List, Dict
from urllib.parse import urljoin, urlparse
from database import Database

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BASE_URL = "https://bildungsserver.berlin-brandenburg.de"
START_URL = f"{BASE_URL}/rlp-online/c-faecher/"


class KompetenzrasterScraper:
    """Scraper für den Berlin-Brandenburg Bildungsserver."""

    def __init__(self, db_path: str = "kompetenzraster.db"):
        """Initialisiert den Scraper."""
        self.db = Database(db_path)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.visited_urls = set()

    def fetch_page(self, url: str) -> Optional[BeautifulSoup]:
        """Lädt eine Seite und gibt den geparsten HTML-Inhalt zurück."""
        if url in self.visited_urls:
            logger.debug(f"URL bereits besucht: {url}")
            return None

        try:
            logger.info(f"Lade Seite: {url}")
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            self.visited_urls.add(url)
            return BeautifulSoup(response.text, 'html.parser')
        except requests.RequestException as e:
            logger.error(f"Fehler beim Laden von {url}: {e}")
            return None

    def extract_fach_links(self, soup: BeautifulSoup) -> List[tuple]:
        """Extrahiert alle Fächer-Links von der Startseite."""
        faecher = []
        
        # Suche nach Links zu Fächer-Seiten
        # Typischerweise sind das Links mit /c-faecher/[fachname] im href
        links = soup.find_all('a', href=True)
        
        for link in links:
            href = link.get('href', '')
            full_url = urljoin(BASE_URL, href)
            
            # Prüfe ob es ein Fächer-Link ist
            if '/c-faecher/' in href and href != '/c-faecher/':
                # Entferne die Basis-URL und /c-faecher/ Prefix für den Fachnamen
                path_parts = href.strip('/').split('/')
                if len(path_parts) >= 2 and path_parts[0] == 'c-faecher':
                    fach_name = path_parts[1]
                    if fach_name and fach_name not in [f[0] for f in faecher]:
                        display_name = link.get_text(strip=True) or fach_name
                        faecher.append((display_name, full_url))
        
        logger.info(f"{len(faecher)} Fächer gefunden")
        return faecher

    def extract_fach_content(self, soup: BeautifulSoup, fach_url: str) -> List[Dict]:
        """Extrahiert Inhalte von einer Fach-Seite."""
        contents = []
        
        # Versuche verschiedene Selektoren für Inhalte
        # Seiten haben unterschiedliche Strukturen, daher mehrere Strategien
        
        # Strategie 1: Haupttitel und Beschreibung
        main_title = soup.find('h1') or soup.find('title')
        if main_title:
            title_text = main_title.get_text(strip=True)
            if title_text:
                # Hauptinhalt extrahieren
                main_content = ""
                content_sections = soup.find_all(['div', 'section', 'article'], class_=lambda x: x and ('content' in x.lower() or 'main' in x.lower() or 'text' in x.lower()))
                if content_sections:
                    main_content = ' '.join([s.get_text(strip=True) for s in content_sections[:3]])
                else:
                    # Fallback: Erste paar Absätze
                    paragraphs = soup.find_all('p')[:5]
                    main_content = ' '.join([p.get_text(strip=True) for p in paragraphs])
                
                contents.append({
                    'titel': title_text,
                    'inhalt': main_content[:1000],  # Begrenzung für Datenbank
                    'url': fach_url
                })
        
        # Strategie 2: Weitere Links/Unterseiten auf der Fach-Seite
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href', '')
            link_url = urljoin(BASE_URL, href)
            
            # Prüfe ob es relevante Unterseiten gibt
            if fach_url in link_url and link_url != fach_url:
                link_text = link.get_text(strip=True)
                if link_text and len(link_text) > 3:
                    # Prüfe ob diese URL bereits gespeichert wurde
                    if not any(c['url'] == link_url for c in contents):
                        contents.append({
                            'titel': link_text,
                            'inhalt': '',
                            'url': link_url
                        })
        
        return contents

    def scrape_fach(self, fach_name: str, fach_url: str):
        """Scrapt ein einzelnes Fach."""
        logger.info(f"Scrape Fach: {fach_name}")
        
        # Fach in Datenbank hinzufügen
        fach_id = self.db.add_fach(fach_name, fach_url)
        if not fach_id:
            logger.warning(f"Konnte Fach nicht hinzufügen: {fach_name}")
            return
        
        # Fach-Seite laden
        soup = self.fetch_page(fach_url)
        if not soup:
            logger.warning(f"Konnte Fach-Seite nicht laden: {fach_url}")
            return
        
        # Inhalte extrahieren
        contents = self.extract_fach_content(soup, fach_url)
        
        # Inhalte in Datenbank speichern
        for content in contents:
            self.db.add_inhalt(
                fach_id=fach_id,
                titel=content['titel'],
                inhalt=content['inhalt'],
                url=content['url']
            )
        
        logger.info(f"Fach {fach_name}: {len(contents)} Inhalte gespeichert")

    def scrape_all(self):
        """Scrapt alle Fächer."""
        logger.info("Starte Scraping aller Fächer")
        
        # Startseite laden
        soup = self.fetch_page(START_URL)
        if not soup:
            logger.error("Konnte Startseite nicht laden")
            return
        
        # Alle Fächer-Links extrahieren
        faecher = self.extract_fach_links(soup)
        
        if not faecher:
            logger.warning("Keine Fächer gefunden")
            return
        
        # Jedes Fach scrapen
        for fach_name, fach_url in faecher:
            try:
                self.scrape_fach(fach_name, fach_url)
                # Pause zwischen Requests um den Server nicht zu überlasten
                time.sleep(1)
            except Exception as e:
                logger.error(f"Fehler beim Scrapen von {fach_name}: {e}")
                continue
        
        logger.info("Scraping abgeschlossen")

    def close(self):
        """Schließt Ressourcen."""
        self.db.close()


def main():
    """Hauptfunktion zum Ausführen des Scrapers."""
    scraper = KompetenzrasterScraper()
    try:
        scraper.scrape_all()
    finally:
        scraper.close()


if __name__ == "__main__":
    main()


"""Test-Spider für Physik-Seite - Extrahiert die gesamte Struktur."""

import scrapy
import re
from urllib.parse import urljoin
from scrapy.http import Request
from ..items import FachItem, KnotenItem


class TestPhysikSpider(scrapy.Spider):
    """Test-Spider für Physik-Seite - zum Testen der Struktur-Extraktion."""

    name = "test_physik"
    allowed_domains = ["bildungsserver.berlin-brandenburg.de"]
    start_urls = ["https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/physik"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.visited_urls = set()

    def parse(self, response):
        """Parst die Physik-Seite und extrahiert die gesamte Struktur."""
        self.logger.info("="*70)
        self.logger.info(f"TEST: Parse Physik-Seite: {response.url}")
        self.logger.info("="*70)

        # 1. Extrahiere Fach-Metadaten
        self.logger.info("\n1. Fach-Metadaten:")
        fach_name = "Physik"
        fach_slug = "physik"
        fach_url = response.url

        beschreibung = response.css("meta[name='description']::attr(content)").get()
        if not beschreibung:
            beschreibung = " ".join(response.css("p::text").getall()[:3])

        stufe = None
        stufe_text = response.css("h1, h2, .stufe, [class*='stufe']::text").getall()
        for text in stufe_text:
            if "stufe" in text.lower():
                stufe = text.strip()
                break

        self.logger.info(f"  Fach: {fach_name}")
        self.logger.info(f"  Beschreibung: {beschreibung[:100] if beschreibung else 'Keine'}...")
        self.logger.info(f"  Stufe: {stufe}")

        # Erstelle FachItem
        fach_item = FachItem(
            name=fach_name,
            slug=fach_slug,
            url=fach_url,
            beschreibung=beschreibung.strip() if beschreibung else None,
            stufe=stufe
        )
        yield fach_item

        # 2. Analysiere Struktur
        self.logger.info("\n2. Struktur-Analyse:")
        all_links = response.css("a[href]").getall()
        list_items = response.css("li").getall()
        nested_lists = response.css("ul ul, ol ol, li ul, li ol").getall()

        self.logger.info(f"  Alle Links: {len(all_links)}")
        self.logger.info(f"  List-Items: {len(list_items)}")
        self.logger.info(f"  Verschachtelte Listen: {len(nested_lists)}")

        # 3. Suche nach Hauptbereichen (Kompetenzen und Inhalte)
        self.logger.info("\n3. Hauptbereiche identifizieren:")
        body_text = response.css("body").get() or ""
        
        # Suche nach "Kompetenzen" und "Inhalte" Bereichen
        kompetenzen_found = "Kompetenzen" in body_text or "kompetenzen" in body_text.lower()
        inhalte_found = "Inhalte" in body_text or "inhalte" in body_text.lower()
        
        self.logger.info(f"  Kompetenzen-Bereich: {'gefunden' if kompetenzen_found else 'nicht gefunden'}")
        self.logger.info(f"  Inhalte-Bereich: {'gefunden' if inhalte_found else 'nicht gefunden'}")

        # 4. Extrahiere alle Links mit Text und Struktur
        self.logger.info("\n4. Link-Struktur:")
        links_data = []
        
        for link in response.css("a[href]"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            if text and text.strip() and href:
                full_url = urljoin(response.url, href)
                links_data.append({
                    "text": text.strip(),
                    "href": href,
                    "url": full_url
                })

        self.logger.info(f"  Gefundene Links mit Text: {len(links_data)}")

        # 5. Finde Root-Knoten (direkt unter Fach)
        self.logger.info("\n5. Root-Knoten suchen:")
        
        # Versuche verschiedene Strategien:
        # Strategie 1: Links in Hauptnavigation/Menü
        root_knoten = []
        
        # Suche nach Links die zu Kompetenzen oder Inhalten führen
        for link_data in links_data:
            text = link_data["text"]
            url = link_data["url"]
            href = link_data["href"]
            
            # Filtere relevante Root-Knoten
            if self._is_root_knoten(text, url, href):
                root_knoten.append(link_data)
                self.logger.info(f"  ✓ Root-Knoten: {text} -> {url[:80]}")

        self.logger.info(f"  Gefundene Root-Knoten: {len(root_knoten)}")

        # 6. Finde Unterseiten (Kompetenzen, Inhalte)
        self.logger.info("\n6. Finde Unterseiten:")
        
        # Finde Links zu Unterseiten
        unterseiten = []
        for link in response.css("a[href]"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            
            if href and text:
                text = text.strip()
                full_url = urljoin(response.url, href)
                
                # Filtere Links zu Unterseiten
                if '/c-faecher/physik/' in full_url and full_url != response.url:
                    if any(keyword in text.lower() for keyword in ['kompetenz', 'inhalt', 'thema', 'standard']):
                        unterseiten.append({
                            'text': text,
                            'url': full_url
                        })
        
        # Entferne Duplikate
        seen = set()
        unique_unterseiten = []
        for link in unterseiten:
            if link['url'] not in seen:
                seen.add(link['url'])
                unique_unterseiten.append(link)
        
        self.logger.info(f"  Gefundene Unterseiten: {len(unique_unterseiten)}")
        for unterseite in unique_unterseiten:
            self.logger.info(f"    - {unterseite['text']}: {unterseite['url']}")
        
        # 7. Folge Links zu Unterseiten und extrahiere Struktur
        self.logger.info("\n7. Folge Unterseiten-Links und extrahiere Struktur:")
        
        for unterseite in unique_unterseiten:
            self.logger.info(f"  -> Besuche: {unterseite['text']}")
            yield Request(
                url=unterseite['url'],
                callback=self.parse_unterseite,
                meta={
                    'fach_name': fach_name,
                    'unterseite_name': unterseite['text'],
                    'parent_pfad': '',
                    'tiefe': 0
                },
                errback=self.errback_handler
            )

        self.logger.info("\n" + "="*70)
        self.logger.info("TEST ABGESCHLOSSEN - Unterseiten werden gefolgt")
        self.logger.info("="*70)

    def parse_unterseite(self, response):
        """Parst eine Unterseite (z.B. Kompetenzen und Standards) und extrahiert die verschachtelte Struktur."""
        # Prüfe ob Response Text ist
        if not hasattr(response, 'text') or response.text is None:
            self.logger.warning(f"Ignoriere nicht-Text Response: {response.url}")
            return

        fach_name = response.meta.get('fach_name')
        unterseite_name = response.meta.get('unterseite_name')
        parent_pfad = response.meta.get('parent_pfad', '')
        tiefe = response.meta.get('tiefe', 0)
        
        self.logger.info("="*70)
        self.logger.info(f"PARSE UNTERSEITE: {unterseite_name}")
        self.logger.info(f"  URL: {response.url}")
        self.logger.info(f"  Tiefe: {tiefe}")
        self.logger.info("="*70)
        
        # Erstelle Root-Knoten für Unterseite
        unterseite_pfad = unterseite_name if not parent_pfad else f"{parent_pfad}/{unterseite_name}"
        
        unterseite_item = KnotenItem(
            fach_name=fach_name,
            parent_name=None,
            name=unterseite_name,
            typ="knoten",
            url=response.url,
            niveau=None,
            nummer=None,
            beschreibung=None,
            kriterien=None,
            beispiele=None,
            reihenfolge=0,
            pfad=unterseite_pfad
        )
        self.logger.info(f"  -> Root-Knoten: {unterseite_name} (Pfad: {unterseite_pfad})")
        yield unterseite_item
        
        # Extrahiere verschachtelte Struktur von dieser Seite
        self.logger.info(f"\n  Extrahiere verschachtelte Struktur von Seite...")
        
        # Markiere URL als besucht
        if response.url not in self.visited_urls:
            self.visited_urls.add(response.url)
        
        # Extrahiere alle Links und erstelle Knoten
        reihenfolge = 0
        for link in response.css("a[href]"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            
            if not href or not text:
                continue
            
            text = text.strip()
            if not text or len(text) < 3:
                continue
            
            full_url = urljoin(response.url, href)
            
            # Prüfe ob Link relevant ist
            if not self._is_relevant_knoten_link(href, text):
                continue
            
            # Bestimme Typ
            knoten_typ = self._determine_typ_from_text(text, full_url)
            niveau = self._extract_niveau(text)
            nummer = self._extract_nummer(text)
            
            knoten_pfad = f"{unterseite_pfad}/{text}" if unterseite_pfad else text
            
            knoten_item = KnotenItem(
                fach_name=fach_name,
                parent_name=unterseite_name,
                name=text,
                typ=knoten_typ,
                url=full_url,
                niveau=niveau,
                nummer=nummer,
                pfad=knoten_pfad,
                reihenfolge=reihenfolge
            )
            
            reihenfolge += 1
            self.logger.info(f"    - {knoten_pfad}: {text[:60]}")
            yield knoten_item
            
            # Prüfe ob verschachtelte Struktur vorhanden ist und folge Link
            if full_url not in self.visited_urls and tiefe < 5:
                # Prüfe ob Link verschachtelte Struktur haben könnte
                if '/c-faecher/physik/' in full_url or '/einzelansicht-der-standards/' in full_url:
                    self.logger.debug(f"      -> Folge Link: {text}")
                    yield Request(
                        url=full_url,
                        callback=self.parse_unterseite,
                        meta={
                            'fach_name': fach_name,
                            'unterseite_name': text,
                            'parent_pfad': knoten_pfad,
                            'tiefe': tiefe + 1
                        },
                        errback=self.errback_handler
                    )
        
        self.logger.info("="*70)

    def _is_root_knoten(self, text, url, href):
        """Prüft ob ein Link ein Root-Knoten ist."""
        # Root-Knoten sind typischerweise:
        # - "Kompetenzen" / "Kompetenzen und Standards"
        # - "Inhalte" / "Themenfelder"
        # - Nicht zu anderen Fächern führend
        # - Nicht Navigation/Footer Links
        
        if not text or len(text.strip()) < 3:
            return False
        
        # Ignoriere Navigation-Links
        if href.startswith('#') or 'navigation' in href.lower() or 'footer' in href.lower():
            return False
        
        # Ignoriere Links zu anderen Fächern
        if '/c-faecher/' in href and 'physik' not in href.lower():
            return False
        
        # Prüfe auf Hauptbereich-Keywords
        text_lower = text.lower()
        if any(keyword in text_lower for keyword in ['kompetenz', 'inhalt', 'themenfeld', 'standard']):
            return True
        
        return False

    def _extract_struktur_von_seite(self, response, fach_name):
        """Extrahiert die gesamte Knoten-Struktur direkt von der Seite."""
        struktur = []
        
        # Finde den Haupt-Content-Bereich (ignoriere Navigation/Footer)
        # Versuche Content-Bereich zu finden
        content_selector = response.css("#content, .content, main, article")
        if not content_selector.getall():
            content_selector = response
        
        self.logger.info(f"    Verwende Content-Bereich mit {len(content_selector.getall())} Elementen")
        
        # Strategie: Finde Links die unter /rlp-online/c-faecher/physik/ liegen
        physik_base = f"{response.url}/"
        relevant_links = []
        
        for link in content_selector.css("a[href]"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            
            if not href or not text:
                continue
                
            text = text.strip()
            if not text or len(text) < 3:
                continue
            
            # Vollständige URL
            full_url = urljoin(response.url, href)
            
            # Filtere: Nur Links die zur Physik-Seite gehören
            if '/c-faecher/physik/' in full_url or '/c-faecher/physik' in full_url:
                if full_url != response.url:  # Nicht die Seite selbst
                    relevant_links.append({
                        "text": text,
                        "href": href,
                        "url": full_url
                    })
            # Auch Detail-Links
            elif '/einzelansicht-der-standards/' in href or '/einzelansicht-der-standards/' in full_url:
                relevant_links.append({
                    "text": text,
                    "href": href,
                    "url": full_url
                })
        
        self.logger.info(f"    Relevante Links gefunden: {len(relevant_links)}")
        
        # Gruppiere nach URL um Duplikate zu vermeiden
        seen_urls = set()
        reihenfolge = 0
        
        for link_data in relevant_links:
            url = link_data["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            
            text = link_data["text"]
            knoten_typ = self._determine_typ_from_text(text, url)
            niveau = self._extract_niveau(text)
            nummer = self._extract_nummer(text)
            
            knoten_item = {
                "fach_name": fach_name,
                "parent_name": None,
                "name": text,
                "typ": knoten_typ,
                "url": url,
                "niveau": niveau,
                "nummer": nummer,
                "pfad": text,
                "reihenfolge": reihenfolge
            }
            
            struktur.append(knoten_item)
            reihenfolge += 1
            
            self.logger.debug(f"      Knoten: {text[:50]} (Typ: {knoten_typ}, Niveau: {niveau or '-'}, Nummer: {nummer or '-'}, URL: {url[:60]})")
        
        return struktur

    def _is_relevant_knoten_link(self, href, text):
        """Prüft ob ein Link ein relevanter Knoten-Link ist."""
        if not text or not text.strip():
            return False
        
        # Ignoriere Navigation
        if href.startswith('#') or 'navigation' in href.lower() or 'footer' in href.lower():
            return False
        
        # Ignoriere Links zu anderen Fächern
        if '/c-faecher/' in href and 'physik' not in href.lower():
            return False
        
        # Ignoriere sehr generische Links
        generic = ['home', 'hilfe', 'kontrast', 'leichte sprache', 'direkt zu', 'rss', 'drucken', 
                   'impressum', 'datenschutz', 'kontakt', 'sitemap', 'grundsätze', 
                   'bildung und erziehung', 'fachübergreifende kompetenzentwicklung']
        text_lower = text.lower()
        if any(g in text_lower for g in generic):
            return False
        
        # Wichtig: Links müssen unter physik-Seite sein oder Detail-Links sein
        if '/c-faecher/physik/' in href or '/einzelansicht-der-standards/' in href:
            return True
        
        return False

    def _determine_typ_from_text(self, text, url):
        """Bestimmt Typ aus Text und URL."""
        text_lower = text.lower()
        
        # Kompetenzstufe
        if self._extract_niveau(text):
            return "kompetenzstufe"
        
        # Inhalt
        if self._extract_nummer(text):
            return "inhalt"
        
        # Standard-Detail-Seite
        if "einzelansicht" in url.lower() or "standard" in url.lower():
            return "kompetenzstufe"
        
        # Sonst Knoten
        return "knoten"

    def _extract_niveau(self, text):
        """Extrahiert Niveau-Kennzeichnung."""
        if not text:
            return None
        
        match = re.search(r'^([DEGM]):', text.strip())
        if match:
            return match.group(1)
        
        match = re.search(r'^([DEGM])\s', text.strip())
        if match:
            return match.group(1)
        
        return None

    def _extract_nummer(self, text):
        """Extrahiert Nummer."""
        if not text:
            return None
        
        match = re.search(r'\(?(\d+)\)?', text.strip())
        if match:
            return match.group(1)
        
        return None

    def errback_handler(self, failure):
        """Behandelt Fehler bei Requests."""
        request = failure.request
        self.logger.error(f"Request fehlgeschlagen: {request.url}")
        if hasattr(failure.value, 'response') and failure.value.response:
            status = failure.value.response.status
            self.logger.error(f"  HTTP-Fehler: {status}")
        else:
            self.logger.error(f"  Fehler: {failure.value}")


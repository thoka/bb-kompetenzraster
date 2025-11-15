"""Test-Spider für alle Fächer - Extrahiert alle Fächer von der Startseite."""

import scrapy
import re
from urllib.parse import urljoin
from scrapy.http import Request
from ..items import FachItem, KnotenItem


class TestFaecherSpider(scrapy.Spider):
    """Test-Spider für alle Fächer - holt alle Fächer von der Startseite."""

    name = "test_faecher"
    allowed_domains = ["bildungsserver.berlin-brandenburg.de"]
    start_urls = ["https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.visited_urls = set()

    def parse(self, response):
        """Parst die Startseite und extrahiert alle Fächer-Links."""
        self.logger.info("="*70)
        self.logger.info(f"TEST: Parse Fächer-Startseite: {response.url}")
        self.logger.info("="*70)

        # Extrahiere alle Fächer-Links
        fach_links = []
        for link in response.css("a[href*='/c-faecher/']"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            
            if not href or not text:
                continue
            
            text = text.strip()
            if not text or len(text) < 2:
                continue
            
            full_url = urljoin(response.url, href)
            
            # Filtere: Nur Fächer-Links (nicht die Startseite selbst)
            if '/c-faecher/' in href and href != '/c-faecher/' and href != '/rlp-online/c-faecher/':
                # Extrahiere Slug aus URL
                path_parts = [p for p in href.strip('/').split('/') if p]
                if len(path_parts) >= 2 and path_parts[-2] == 'c-faecher':
                    slug = path_parts[-1]
                    
                    # Prüfe ob Link bereits vorhanden (Duplikate vermeiden)
                    if slug not in [f['slug'] for f in fach_links]:
                        fach_links.append({
                            'name': text,
                            'slug': slug,
                            'url': full_url
                        })

        self.logger.info(f"\nGefundene Fächer: {len(fach_links)}")
        for i, fach in enumerate(fach_links[:10], 1):
            self.logger.info(f"  {i:2d}. {fach['name']}: {fach['slug']}")
        
        if len(fach_links) > 10:
            self.logger.info(f"  ... und {len(fach_links) - 10} weitere")

        # Erstelle Requests für jedes Fach
        self.logger.info("\nErstelle Requests für Fächer...")
        for fach in fach_links:
            self.logger.info(f"  -> Besuche: {fach['name']}")
            yield Request(
                url=fach['url'],
                callback=self.parse_fach,
                meta={
                    'fach_name': fach['name'],
                    'fach_slug': fach['slug'],
                    'fach_url': fach['url']
                },
                errback=self.errback_handler
            )

        self.logger.info("\n" + "="*70)

    def parse_fach(self, response):
        """Parst eine Fach-Seite und extrahiert die gesamte Struktur."""
        # Prüfe ob Response Text ist
        if not hasattr(response, 'text') or response.text is None:
            self.logger.warning(f"Ignoriere nicht-Text Response: {response.url}")
            return

        fach_name = response.meta.get('fach_name')
        fach_slug = response.meta.get('fach_slug')
        fach_url = response.meta.get('fach_url', response.url)

        self.logger.info("="*70)
        self.logger.info(f"PARSE FACH: {fach_name}")
        self.logger.info(f"  URL: {response.url}")
        self.logger.info("="*70)

        # Extrahiere Fach-Metadaten
        beschreibung = response.css("meta[name='description']::attr(content)").get()
        if not beschreibung:
            beschreibung = " ".join(response.css("p::text").getall()[:3])

        stufe = None
        stufe_text = response.css("h1, h2, .stufe, [class*='stufe']::text").getall()
        for text in stufe_text:
            if "stufe" in text.lower():
                stufe = text.strip()
                break

        # Erstelle FachItem
        fach_item = FachItem(
            name=fach_name,
            slug=fach_slug,
            url=fach_url,
            beschreibung=beschreibung.strip() if beschreibung else None,
            stufe=stufe
        )
        yield fach_item

        # Finde Unterseiten (Kompetenzen, Inhalte)
        self.logger.info(f"\nFinde Unterseiten für {fach_name}...")
        
        # Finde Links zu Unterseiten
        unterseiten = []
        for link in response.css("a[href]"):
            href = link.css("::attr(href)").get()
            text = link.css("::text").get()
            
            if href and text:
                text = text.strip()
                full_url = urljoin(response.url, href)
                
                # Filtere Links zu Unterseiten
                if f'/c-faecher/{fach_slug}/' in full_url and full_url != response.url:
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
        
        # Folge Links zu Unterseiten
        for unterseite in unique_unterseiten:
            self.logger.info(f"  -> Besuche: {unterseite['text']}")
            yield Request(
                url=unterseite['url'],
                callback=self.parse_unterseite,
                meta={
                    'fach_name': fach_name,
                    'fach_slug': fach_slug,
                    'unterseite_name': unterseite['text'],
                    'parent_pfad': '',
                    'tiefe': 0
                },
                errback=self.errback_handler
            )

    def parse_unterseite(self, response):
        """Parst eine Unterseite (z.B. Kompetenzen und Standards) und extrahiert die verschachtelte Struktur."""
        # Prüfe ob Response Text ist
        if not hasattr(response, 'text') or response.text is None:
            self.logger.warning(f"Ignoriere nicht-Text Response: {response.url}")
            return

        fach_name = response.meta.get('fach_name')
        fach_slug = response.meta.get('fach_slug')
        unterseite_name = response.meta.get('unterseite_name')
        parent_pfad = response.meta.get('parent_pfad', '')
        tiefe = response.meta.get('tiefe', 0)

        # Markiere URL als besucht
        if response.url not in self.visited_urls:
            self.visited_urls.add(response.url)
        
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
        yield unterseite_item
        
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
            if not self._is_relevant_knoten_link(href, text, fach_slug):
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
            yield knoten_item
            
            # Prüfe ob verschachtelte Struktur vorhanden ist und folge Link
            if full_url not in self.visited_urls and tiefe < 5:
                # Prüfe ob Link verschachtelte Struktur haben könnte
                if f'/c-faecher/{fach_slug}/' in full_url or '/einzelansicht-der-standards/' in full_url:
                    yield Request(
                        url=full_url,
                        callback=self.parse_unterseite,
                        meta={
                            'fach_name': fach_name,
                            'fach_slug': fach_slug,
                            'unterseite_name': text,
                            'parent_pfad': knoten_pfad,
                            'tiefe': tiefe + 1
                        },
                        errback=self.errback_handler
                    )

    def _is_relevant_knoten_link(self, href, text, fach_slug):
        """Prüft ob ein Link ein relevanter Knoten-Link ist."""
        if not text or not text.strip():
            return False
        
        # Ignoriere Navigation
        if href.startswith('#') or 'navigation' in href.lower() or 'footer' in href.lower():
            return False
        
        # Ignoriere Links zu anderen Fächern
        if '/c-faecher/' in href and fach_slug not in href.lower():
            return False
        
        # Ignoriere sehr generische Links
        generic = ['home', 'hilfe', 'kontrast', 'leichte sprache', 'direkt zu', 'rss', 'drucken', 
                   'impressum', 'datenschutz', 'kontakt', 'sitemap', 'grundsätze', 
                   'bildung und erziehung', 'fachübergreifende kompetenzentwicklung']
        text_lower = text.lower()
        if any(g in text_lower for g in generic):
            return False
        
        # Wichtig: Links müssen unter Fach-Seite sein oder Detail-Links sein
        if f'/c-faecher/{fach_slug}/' in href or '/einzelansicht-der-standards/' in href:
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


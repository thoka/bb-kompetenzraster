"""Spider für Berlin-Brandenburg Bildungsserver - Extrahiert alle Fächer mit rekursiver Knotenstruktur."""

import scrapy
import re
from urllib.parse import urljoin, urlparse
from scrapy.http import Request
from ..items import FachItem, KnotenItem


class BildungsserverSpider(scrapy.Spider):
    """Spider für Bildungsserver Berlin-Brandenburg."""

    name = "bildungsserver"
    allowed_domains = ["bildungsserver.berlin-brandenburg.de"]
    start_urls = ["https://bildungsserver.berlin-brandenburg.de/rlp-online/c-faecher/"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.visited_urls = set()
        self.fach_names = {}  # URL -> Fach-Name
        self.knoten_pfade = {}  # (fach_name, url) -> pfad

    def parse(self, response):
        """Parst die Startseite und extrahiert alle Fächer-Links."""
        self.logger.info(f"Parse Startseite: {response.url}")

        # Extrahiere alle Fächer-Links
        fach_links = response.css("a[href*='/c-faecher/']::attr(href)").getall()
        fach_names = response.css("a[href*='/c-faecher/']::text").getall()

        # Bereinige und filtere Fächer-Links
        faecher = []
        for link, name in zip(fach_links, fach_names):
            full_url = urljoin(response.url, link)
            
            # Prüfe ob es ein Fächer-Link ist (nicht die Startseite selbst)
            if '/c-faecher/' in link and link != '/c-faecher/' and link != '/rlp-online/c-faecher/':
                # Extrahiere Slug aus URL
                path_parts = [p for p in link.strip('/').split('/') if p]
                if len(path_parts) >= 2 and path_parts[-2] == 'c-faecher':
                    slug = path_parts[-1]
                    if slug and slug not in [f[2] for f in faecher]:
                        faecher.append((name.strip(), slug, full_url))

        self.logger.info(f"{len(faecher)} Fächer gefunden")
        self.logger.debug(f"Fächer-Liste: {[f[0] for f in faecher[:10]]}...")  # Erste 10 Fächer

        # Erstelle Requests für jedes Fach
        for i, (fach_name, slug, fach_url) in enumerate(faecher, 1):
            self.logger.debug(f"Erstelle Request für Fach {i}/{len(faecher)}: {fach_name}")
            yield Request(
                url=fach_url,
                callback=self.parse_fach,
                meta={"fach_name": fach_name, "fach_slug": slug, "fach_url": fach_url},
                dont_filter=False,
                errback=self.errback_handler
            )

    def parse_fach(self, response):
        """Parst eine Fach-Seite und extrahiert Metadaten sowie Root-Knoten."""
        fach_name = response.meta.get("fach_name")
        fach_slug = response.meta.get("fach_slug")
        fach_url = response.meta.get("fach_url", response.url)

        self.logger.info(f"Parse Fach: {fach_name} ({fach_url})")

        # Speichere Fach-URL für später
        self.fach_names[response.url] = fach_name

        # Extrahiere Fach-Metadaten
        beschreibung = response.css("meta[name='description']::attr(content)").get()
        if not beschreibung:
            beschreibung = " ".join(response.css("p::text").getall()[:3])

        # Extrahiere Stufe (falls vorhanden)
        stufe = None
        stufe_text = response.css("h1, h2, .stufe, [class*='stufe']::text").getall()
        for text in stufe_text:
            if "stufe" in text.lower():
                stufe = text.strip()
                break

        self.logger.debug(f"  Beschreibung: {beschreibung[:100] if beschreibung else 'Keine'}...")
        self.logger.debug(f"  Stufe: {stufe}")

        # Erstelle FachItem
        fach_item = FachItem(
            name=fach_name,
            slug=fach_slug,
            url=fach_url,
            beschreibung=beschreibung.strip() if beschreibung else None,
            stufe=stufe
        )
        yield fach_item

        # Finde Root-Knoten (direkt unter Fach)
        root_knoten = self._extract_knoten(response, fach_name, None, "")
        self.logger.info(f"  {len(root_knoten)} Root-Knoten gefunden für Fach {fach_name}")

        # Erstelle Requests für Root-Knoten
        for i, knoten_data in enumerate(root_knoten, 1):
            knoten_name = knoten_data.get("name", "")
            knoten_url = knoten_data.get("url")
            pfad = knoten_data.get("pfad", knoten_name)
            self.logger.debug(f"  Root-Knoten {i}/{len(root_knoten)}: {knoten_name}")

            if knoten_url and knoten_url not in self.visited_urls:
                self.visited_urls.add(knoten_url)
                self.logger.debug(f"    Folge Link zu Knoten: {knoten_name} -> {knoten_url}")
                yield Request(
                    url=knoten_url,
                    callback=self.parse_knoten,
                    meta={
                        "fach_name": fach_name,
                        "parent_name": None,
                        "parent_pfad": "",
                        "knoten_name": knoten_name,
                        "knoten_pfad": pfad,
                        "reihenfolge": knoten_data.get("reihenfolge", 0)
                    },
                    dont_filter=False,
                    errback=self.errback_handler
                )
            else:
                # Keine separate URL, direkt als Knoten speichern
                self.logger.debug(f"    Speichere Knoten direkt (keine URL): {knoten_name}")
                yield self._create_knoten_item(fach_name, None, "", knoten_data)

    def parse_knoten(self, response):
        """Parst einen Knoten rekursiv."""
        # Prüfe ob Response Text ist (nicht PDF oder andere Binärdateien)
        if not hasattr(response, 'text') or response.text is None:
            self.logger.warning(f"Ignoriere nicht-Text Response: {response.url} (Content-Type: {response.headers.get('Content-Type', b'unknown').decode()})")
            return

        fach_name = response.meta.get("fach_name")
        parent_name = response.meta.get("parent_name")
        parent_pfad = response.meta.get("parent_pfad", "")
        knoten_name = response.meta.get("knoten_name")
        knoten_pfad = response.meta.get("knoten_pfad", knoten_name)
        reihenfolge = response.meta.get("reihenfolge", 0)

        self.logger.debug(f"Parse Knoten: {knoten_pfad} (Fach: {fach_name}, Parent: {parent_name or 'ROOT'})")
        self.logger.debug(f"  URL: {response.url}")

        # Bestimme Typ des Knotens
        try:
            knoten_typ = self._determine_knoten_typ(response, knoten_name)
            self.logger.debug(f"  Typ bestimmt: {knoten_typ}")
        except Exception as e:
            self.logger.error(f"  Fehler bei Typ-Bestimmung: {e}")
            knoten_typ = "knoten"  # Fallback

        # Extrahiere Metadaten
        beschreibung = self._extract_beschreibung(response)
        niveau = self._extract_niveau(knoten_name)
        nummer = self._extract_nummer(knoten_name)

        # Wenn es eine Kompetenzstufe ist, extrahiere Details
        kriterien = None
        beispiele = None
        if knoten_typ == "kompetenzstufe":
            kriterien = self._extract_kriterien(response)
            beispiele = self._extract_beispiele(response)

        # Erstelle KnotenItem
        knoten_item = KnotenItem(
            fach_name=fach_name,
            parent_name=parent_name,
            name=knoten_name,
            typ=knoten_typ,
            url=response.url,
            niveau=niveau,
            nummer=nummer,
            beschreibung=beschreibung,
            kriterien=kriterien,
            beispiele=beispiele,
            reihenfolge=reihenfolge,
            pfad=knoten_pfad
        )
        self.logger.info(f"  -> KnotenItem: {knoten_name} (Typ: {knoten_typ}, Niveau: {niveau}, Nummer: {nummer})")
        if beschreibung:
            self.logger.debug(f"     Beschreibung: {beschreibung[:100]}...")
        yield knoten_item

        # Wenn es ein normaler Knoten ist (nicht Blattknoten), finde Kinder
        if knoten_typ == "knoten":
            self.logger.debug(f"  Suche nach Kind-Knoten...")
            kinder = self._extract_knoten(response, fach_name, knoten_name, knoten_pfad)
            self.logger.debug(f"  {len(kinder)} Kind-Knoten gefunden")

            for i, kind_data in enumerate(kinder, 1):
                kind_name = kind_data.get("name", "")
                kind_url = kind_data.get("url")
                kind_pfad = f"{knoten_pfad}/{kind_name}" if knoten_pfad else kind_name

                self.logger.debug(f"    Kind {i}/{len(kinder)}: {kind_name}")

                if kind_url and kind_url not in self.visited_urls:
                    self.visited_urls.add(kind_url)
                    self.logger.debug(f"      Folge Link: {kind_url}")
                    yield Request(
                        url=kind_url,
                        callback=self.parse_knoten,
                        meta={
                            "fach_name": fach_name,
                            "parent_name": knoten_name,
                            "parent_pfad": knoten_pfad,
                            "knoten_name": kind_name,
                            "knoten_pfad": kind_pfad,
                            "reihenfolge": kind_data.get("reihenfolge", 0)
                        },
                        dont_filter=False,
                        errback=self.errback_handler
                    )
                else:
                    # Keine separate URL, direkt als Knoten speichern
                    kind_data["pfad"] = kind_pfad
                    self.logger.debug(f"      Speichere direkt (keine URL): {kind_name}")
                    yield self._create_knoten_item(fach_name, knoten_name, knoten_pfad, kind_data)
        else:
            self.logger.debug(f"  Blattknoten ({knoten_typ}), keine weiteren Kinder")

    def _extract_knoten(self, response, fach_name, parent_name, parent_pfad):
        """Extrahiert Knoten von einer Seite."""
        knoten_list = []

        # Prüfe ob Response Text ist
        if not hasattr(response, 'text') or response.text is None:
            self.logger.warning(f"Kann Knoten nicht extrahieren - keine Text-Response: {response.url}")
            return knoten_list

        try:
            # Versuche verschiedene Selektoren für Links/Überschriften
            links = response.css("a[href]::attr(href)").getall()
            link_texts = response.css("a[href]::text").getall()

            self.logger.debug(f"  Gefunden: {len(links)} Links, {len(link_texts)} Link-Texte")

            # Auch Überschriften als potentielle Knoten
            headings = response.css("h1, h2, h3, h4, h5, h6::text").getall()
            self.logger.debug(f"  Gefunden: {len(headings)} Überschriften")

            for i, (link, text) in enumerate(zip(links, link_texts)):
                if not text or not text.strip():
                    continue
                    
                full_url = urljoin(response.url, link)
                
                # Filtere relevante Links
                if self._is_relevant_link(full_url, response.url):
                    knoten_list.append({
                        "name": text.strip(),
                        "url": full_url,
                        "reihenfolge": i
                    })

            self.logger.debug(f"  {len(knoten_list)} relevante Knoten extrahiert")
        except Exception as e:
            self.logger.error(f"Fehler beim Extrahieren von Knoten: {e}")

        return knoten_list

    def _is_relevant_link(self, link_url, current_url):
        """Prüft ob ein Link relevant ist (zur gleichen Domain/Fach gehört)."""
        # Vereinfachte Prüfung: Link sollte zur gleichen Domain gehören
        # und nicht zu einer anderen Seite führen
        return "bildungsserver.berlin-brandenburg.de" in link_url

    def _determine_knoten_typ(self, response, knoten_name):
        """Bestimmt den Typ eines Knotens."""
        # Prüfe ob Response Text ist
        if not hasattr(response, 'text') or response.text is None:
            return "knoten"  # Fallback für nicht-Text-Inhalte

        # Prüfe auf Kompetenzstufe (Niveau-Kennzeichnung)
        niveau = self._extract_niveau(knoten_name)
        if niveau:
            return "kompetenzstufe"

        # Prüfe auf Inhalt (Nummerierung)
        nummer = self._extract_nummer(knoten_name)
        if nummer:
            return "inhalt"

        # Prüfe ob es Kind-Elemente gibt
        try:
            has_children = bool(response.css("a[href], ul li, ol li").getall())
        except Exception as e:
            self.logger.warning(f"Fehler beim Prüfen von Kind-Elementen: {e}")
            has_children = False

        if has_children:
            return "knoten"
        else:
            # Versuche über URL zu bestimmen
            if "standard" in response.url.lower() or "einzelansicht" in response.url.lower():
                return "kompetenzstufe"
            return "inhalt"

    def _extract_niveau(self, text):
        """Extrahiert Niveau-Kennzeichnung aus Text (z.B. 'D:', 'E:', 'G:', 'M:')."""
        if not text:
            return None
        
        # Suche nach Muster wie "D:", "E:", "G:", "M:"
        match = re.search(r'^([DEGM]):', text.strip())
        if match:
            return match.group(1)
        
        # Oder einfach einzelne Buchstaben am Anfang
        match = re.search(r'^([DEGM])\s', text.strip())
        if match:
            return match.group(1)
        
        return None

    def _extract_nummer(self, text):
        """Extrahiert Nummer aus Text (z.B. '(1)', '(2)', '1)', '1.')."""
        if not text:
            return None
        
        # Suche nach Muster wie "(1)", "(2)", "1)", "1."
        match = re.search(r'\(?(\d+)\)?', text.strip())
        if match:
            return match.group(1)
        
        return None

    def _extract_beschreibung(self, response):
        """Extrahiert Beschreibung von einer Seite."""
        # Versuche verschiedene Selektoren
        beschreibung = response.css("meta[name='description']::attr(content)").get()
        if beschreibung:
            return beschreibung.strip()

        beschreibung = " ".join(response.css("p::text").getall()[:5])
        if beschreibung:
            return beschreibung.strip()[:1000]  # Begrenzung

        return None

    def _extract_kriterien(self, response):
        """Extrahiert Kriterien von einer Kompetenzstufen-Seite."""
        # Suche nach Abschnitten mit "Kriterien", "Bewertung", etc.
        kriterien_section = response.css("[class*='kriterien'], [class*='bewertung']::text").getall()
        if kriterien_section:
            return " ".join(kriterien_section).strip()[:1000]

        return None

    def _extract_beispiele(self, response):
        """Extrahiert Beispiele von einer Kompetenzstufen-Seite."""
        # Suche nach Abschnitten mit "Beispiel", "Aufgabe", etc.
        beispiele_section = response.css("[class*='beispiel'], [class*='aufgabe']::text").getall()
        if beispiele_section:
            return " ".join(beispiele_section).strip()[:1000]

        return None

    def _create_knoten_item(self, fach_name, parent_name, parent_pfad, knoten_data):
        """Erstellt ein KnotenItem aus Knoten-Daten."""
        knoten_name = knoten_data["name"]
        knoten_pfad = knoten_data.get("pfad", f"{parent_pfad}/{knoten_name}" if parent_pfad else knoten_name)
        knoten_typ = self._determine_knoten_typ_from_name(knoten_name)
        niveau = self._extract_niveau(knoten_name)
        nummer = self._extract_nummer(knoten_name)

        return KnotenItem(
            fach_name=fach_name,
            parent_name=parent_name,
            name=knoten_name,
            typ=knoten_typ,
            url=knoten_data.get("url"),
            niveau=niveau,
            nummer=nummer,
            beschreibung=None,
            kriterien=None,
            beispiele=None,
            reihenfolge=knoten_data.get("reihenfolge", 0),
            pfad=knoten_pfad
        )

    def _determine_knoten_typ_from_name(self, name):
        """Bestimmt Typ eines Knotens nur aus dem Namen."""
        if self._extract_niveau(name):
            return "kompetenzstufe"
        if self._extract_nummer(name):
            return "inhalt"
        return "knoten"

    def errback_handler(self, failure):
        """Behandelt Fehler bei Requests."""
        request = failure.request
        self.logger.error(f"Request fehlgeschlagen: {request.url}")
        self.logger.error(f"  Fehler: {failure.value}")
        
        # Logge nur kritische Fehler, ignoriere normale Fehler (404, etc.)
        if hasattr(failure.value, 'response') and failure.value.response:
            status = failure.value.response.status
            if status >= 500:
                self.logger.error(f"  Server-Fehler {status}")
            elif status == 404:
                self.logger.debug(f"  Seite nicht gefunden (404)")
            else:
                self.logger.warning(f"  HTTP-Fehler {status}")


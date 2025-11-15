"""Scrapy Items für BB Kompetenzraster Scraper."""

import scrapy


class FachItem(scrapy.Item):
    """Item für ein Fach."""
    name = scrapy.Field()
    slug = scrapy.Field()
    url = scrapy.Field()
    beschreibung = scrapy.Field()
    stufe = scrapy.Field()


class KnotenItem(scrapy.Item):
    """Item für einen Knoten in der hierarchischen Struktur."""
    fach_name = scrapy.Field()  # Referenz zum Fach (Name wird zu ID aufgelöst)
    parent_name = scrapy.Field()  # Referenz zum Parent (Name wird zu ID aufgelöst, optional)
    name = scrapy.Field()
    typ = scrapy.Field()  # 'knoten', 'kompetenzstufe', 'inhalt'
    url = scrapy.Field()
    niveau = scrapy.Field()
    nummer = scrapy.Field()
    beschreibung = scrapy.Field()
    kriterien = scrapy.Field()
    beispiele = scrapy.Field()
    reihenfolge = scrapy.Field()
    pfad = scrapy.Field()


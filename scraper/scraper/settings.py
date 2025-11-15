"""Scrapy settings for scraper project."""

BOT_NAME = "scraper"

SPIDER_MODULES = ["scraper.scraper.spiders"]
NEWSPIDER_MODULE = "scraper.scraper.spiders"

# Obey robots.txt rules
ROBOTSTXT_OBEY = True

# Configure delays for requests
DOWNLOAD_DELAY = 1
RANDOMIZE_DOWNLOAD_DELAY = 0.5

# User agent
USER_AGENT = "bb-kompetenzraster-scraper (+https://github.com)"

# Configure pipelines
ITEM_PIPELINES = {
    "scraper.scraper.pipelines.DatabasePipeline": 300,
    "scraper.scraper.pipelines.YamlExportPipeline": 400,
}

# YAML export directory
YAML_OUTPUT_DIR = "exports"

# Enable logging
LOG_LEVEL = "DEBUG"

# Log format with more details
LOG_FORMAT = '%(asctime)s [%(name)s] %(levelname)s: %(message)s'
LOG_DATEFORMAT = '%Y-%m-%d %H:%M:%S'

# Enable and configure the AutoThrottle extension
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 1
AUTOTHROTTLE_MAX_DELAY = 10
AUTOTHROTTLE_TARGET_CONCURRENCY = 1.0

# Retry settings
RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [500, 502, 503, 504, 408, 429]

# Database path
DB_PATH = "kompetenzraster.db"


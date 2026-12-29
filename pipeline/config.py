from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_ARCHIVE = DATA / "raw" / "archive"
RAW_LIVE = DATA / "raw" / "live"
EXPORTS = DATA / "exports"
WAREHOUSE = DATA / "warehouse.duckdb"
SQL_DIR = ROOT / "sql"

ARCHIVE_URL = "https://data.gharchive.org/{hour}.json.gz"
EVENTS_API = "https://api.github.com/events"


def ensure_dirs():
    for d in (RAW_ARCHIVE, RAW_LIVE, EXPORTS):
        d.mkdir(parents=True, exist_ok=True)

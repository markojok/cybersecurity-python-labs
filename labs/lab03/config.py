"""Configuration for lab 3 (variant 5)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = DATA_DIR / "lab3.sqlite3"
SCHEMA_PATH = BASE_DIR / "schema.sql"
SEED_PATH = DATA_DIR / "seed.json"

VARIANT_NUMBER = 5
DOMAIN_NAME = "Облік спрацювань засобів захисту"
UNIT = "подій"
THRESHOLD = 15
VALUE_MIN = 0
VALUE_MAX = None

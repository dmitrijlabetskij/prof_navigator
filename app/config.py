"""
Конфигурация приложения «Профессиональный навигатор».
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
GRAPH_DATA_PATH = DATA_DIR / "sverdlovsk_graph.json"
DATABASE_PATH = Path(os.getenv("NAV_DB", BASE_DIR / "navigator.sqlite3"))

HOST = "127.0.0.1"
PORT = 8000
DEBUG = os.getenv("NAV_DEBUG") == "1"


import os
from urllib.parse import urlparse
import mysql.connector


def get_db_config():
    db_url = os.environ.get("DATABASE_URL") or os.environ.get("MYSQL_URL")
    if db_url:
        parsed = urlparse(db_url)
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": parsed.username or "root",
            "password": parsed.password or "",
            "database": (parsed.path or "/CampusHub").lstrip("/") or "CampusHub",
        }

    return {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", "Anu6421@#rag"),
        "database": os.environ.get("DB_NAME", "CampusHub"),
    }


def get_db():
    return mysql.connector.connect(**get_db_config())

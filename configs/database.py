import os
import mysql.connector


def get_db_config():
    return {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", "Anu6421@#rag"),
        "database": os.environ.get("DB_NAME", "CampusHub"),
    }


def get_db():
    return mysql.connector.connect(**get_db_config())

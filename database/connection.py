from configs.database import get_db


def create_connection():
    return get_db()

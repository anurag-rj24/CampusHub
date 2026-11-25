from contextlib import contextmanager
from configs.database import get_db


def create_connection():
    return get_db()


@contextmanager
def db_cursor(dictionary=True, commit=False):
    connection = create_connection()
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield cursor
        if commit:
            connection.commit()
    except Exception as error:
        if commit:
            connection.rollback()
        print(f"\nDatabase Error: {error}")
    finally:
        cursor.close()
        connection.close()

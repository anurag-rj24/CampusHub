import os
import sys
import time
import mysql.connector
from configs.database import get_db_config


def wait_for_mysql_and_init():
    full_cfg = get_db_config()
    db_name = full_cfg["database"]
    server_cfg = {k: v for k, v in full_cfg.items() if k != "database"}

    for attempt in range(1, 31):
        try:
            try:
                conn = mysql.connector.connect(**full_cfg)
            except mysql.connector.Error as err:
                if err.errno != 1049:  # Unknown database
                    raise
                conn = mysql.connector.connect(**server_cfg)
                cur = conn.cursor()
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                cur.execute(f"USE `{db_name}`")
                cur.close()

            cur = conn.cursor()
            cur.execute("SHOW TABLES LIKE 'users'")
            has_users_table = cur.fetchone() is not None
            user_count = 0
            if has_users_table:
                cur.execute("SELECT COUNT(*) FROM users")
                user_count = cur.fetchone()[0]
            cur.close()
            conn.close()

            if not has_users_table or user_count == 0:
                print("[docker-boot] Initializing CampusHub database schema and seed data...")
                from utils.init_schema import init_database
                init_database()
            else:
                print(f"[docker-boot] Database '{db_name}' ready ({user_count} users).")
            return
        except Exception as exc:
            print(f"[docker-boot] Waiting for MySQL ({attempt}/30): {exc}")
            time.sleep(2)

    raise RuntimeError("MySQL did not become ready in time.")


if __name__ == "__main__":
    wait_for_mysql_and_init()
    port = os.environ.get("PORT", "5000")
    os.execvp(
        "gunicorn",
        ["gunicorn", "-w", "2", "-b", f"0.0.0.0:{port}", "--timeout", "120", "app:app"],
    )

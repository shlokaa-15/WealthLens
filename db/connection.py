"""Opening database connections and running work as one transaction."""

from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor

import config


def get_connection():
    """Open a new connection to the database named in config.DATABASE_URL."""
    return psycopg2.connect(config.DATABASE_URL)


@contextmanager
def transaction():
    """Give a cursor for one unit of work: commit if it all works, else roll back.

    Usage:
        with transaction() as cur:
            cur.execute("SELECT ... WHERE id = %s", (some_id,))
            row = cur.fetchone()   # a dict, e.g. row["name"]

    The connection is always closed at the end, even after an error.
    """
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

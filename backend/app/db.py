"""Database connection pool. The address comes from DATABASE_URL."""
import os

from psycopg_pool import ConnectionPool

pool = ConnectionPool(os.environ["DATABASE_URL"], open=False,
                      check=ConnectionPool.check_connection)

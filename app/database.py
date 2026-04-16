import psycopg2
from psycopg2 import pool
import os
import logging
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

try:
    db_pool = psycopg2.pool.ThreadedConnectionPool(1, 10, os.getenv("DATABASE_URL"))
    logger.info("Database connection pool initialized successfully.")
except Exception as e:
    logger.error(f"Failed to create connection pool: {e}")
    db_pool = None

def get_db_connection():
    """Gets a connection from the pool."""
    if not db_pool:
        raise Exception("Database pool is not initialized")
    return db_pool.getconn()

def release_db_connection(conn):
    """Returns a connection back to the pool."""
    if db_pool and conn:
        db_pool.putconn(conn)
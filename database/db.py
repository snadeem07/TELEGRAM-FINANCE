"""Database connection and utilities"""
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from psycopg2.pool import SimpleConnectionPool
from contextlib import contextmanager
import logging
from config import Config

logger = logging.getLogger(__name__)

# Connection pool
_pool = None

def init_db_pool():
    """Initialize database connection pool"""
    global _pool
    if _pool is None:
        try:
            _pool = SimpleConnectionPool(
                minconn=1,
                maxconn=10,
                dsn=Config.DATABASE_URL
            )
            logger.info("Database connection pool initialized")
        except Exception as e:
            logger.error(f"Failed to initialize database pool: {e}")
            raise

def close_db_pool():
    """Close database connection pool"""
    global _pool
    if _pool:
        _pool.closeall()
        logger.info("Database connection pool closed")

@contextmanager
def get_db_connection():
    """Get database connection from pool"""
    global _pool
    if _pool is None:
        init_db_pool()

    conn = _pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        _pool.putconn(conn)

def execute_query(query, params=None, fetch=False, fetch_one=False):
    """Execute a query and optionally fetch results"""
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params or ())

            if fetch_one:
                return cur.fetchone()
            elif fetch:
                return cur.fetchall()
            else:
                return cur.rowcount

def execute_many(query, params_list):
    """Execute query with multiple parameter sets"""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(query, params_list)
            return cur.rowcount

def init_schema():
    """Initialize database schema"""
    try:
        with open('database/schema.sql', 'r') as f:
            schema_sql = f.read()

        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(schema_sql)

        logger.info("Database schema initialized successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize schema: {e}")
        return False

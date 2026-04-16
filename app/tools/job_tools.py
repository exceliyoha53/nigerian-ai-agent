import psycopg2
import psycopg2.extras
import os
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

try:
    db_pool = psycopg2.pool.ThreadedConnectionPool(1, 10, os.getenv("DATABASE_URL"))
except Exception as e:
    logger.error(f"Failed to create connection pool: {e}")
    db_pool = None


def get_db_connection():
    """
    Gets a connection from the pool.
    Uses the same nigerian_jobs PostgreSQL vault from Month 1.
    """
    if not db_pool:
        raise Exception("Database pool is not initialized")
    return db_pool.getconn()


def release_db_connection(conn):
    """Returns a connection back to the pool."""
    if db_pool and conn:
        db_pool.putconn(conn)


def search_jobs(location: str, limit: int = 5) -> list[dict]:
    """
    Searches the Nigerian jobs vault by location.
    Called by the agent when user asks about jobs in a specific city.

    Parameters:
        location (str): City or region to search e.g. Lagos, Abuja, Remote
        limit (int): Maximum number of results to return

    Returns:
        list[dict]: Job listings with title, company, location, salary, url
    """
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            query = """
                SELECT title, company, location, salary, job_url
                FROM jobs
                WHERE location ILIKE %s
                ORDER BY scraped_at DESC
                LIMIT %s
            """
            cursor.execute(query, (f"%{location}%", limit))
            results = cursor.fetchall()
            logger.info(f"search_jobs({location}) returned {len(results)} results")
            return results

    except Exception as e:
        logger.error(f"search_jobs error: {e}")
        return []

    finally:
        if conn:
            release_db_connection(conn)


def get_latest_jobs(limit: int = 5) -> list[dict]:
    """
    Returns the most recently scraped jobs from the vault.
    Called by the agent when user asks for latest or recent jobs.

    Parameters:
        limit (int): Number of jobs to return

    Returns:
        list[dict]: Most recent job listings
    """
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            query = """
            SELECT title, company, location, salary, job_url
            FROM jobs
            ORDER BY scraped_at DESC
            LIMIT %s
        """
        cursor.execute(query, (limit,))
        results = cursor.fetchall()
        logger.info(f"get_latest_jobs() returned {len(results)} results")
        return results

    except Exception as e:
        logger.error(f"get_latest_jobs error: {e}")
        return []

    finally:
        if conn:
            release_db_connection(conn)


def get_jobs_by_keyword(keyword: str, limit: int = 10) -> list[dict]:
    """
    Searches jobs by keyword in the title.
    Called when user asks for specific job types e.g. 'software engineer jobs'.

    Parameters:
        keyword (str): Job title keyword e.g. engineer, manager, analyst
        limit (int): Maximum results to return

    Returns:
        list[dict]: Matching job listings
    """
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            query = """
            SELECT title, company, location, salary, job_url
            FROM jobs
            WHERE LOWER(title) LIKE LOWER(%s)
            ORDER BY scraped_at DESC
            LIMIT %s
        """
        cursor.execute(query, (f"%{keyword}%", limit))
        results = cursor.fetchall()
        logger.info(f"get_jobs_by_keyword({keyword}) returned {len(results)} results")
        return results

    except Exception as e:
        logger.error(f"get_jobs_by_keyword error: {e}")
        return []

    finally:
        if conn:
            release_db_connection(conn)


def get_vault_stats() -> dict:
    """
    Returns statistics about the jobs database.
    Called when user asks how many jobs are available or when data was last updated.

    Returns:
        dict: total_jobs count and last scrape timestamp
    """
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            query = """
                SELECT 
                    COUNT(*) AS total, 
                    MAX(scraped_at) AS last_scrape 
                FROM jobs
            """
            cursor.execute(query)
            result = cursor.fetchone()

            stats = {
                "total_jobs": result["total"] if result else 0,
                "last_scrape": str(result["last_scrape"])
                if result and result["last_scrape"]
                else "Never",
            }

            logger.info(f"get_vault_stats returned: {stats}")
            return stats

    except Exception as e:
        logger.error(f"get_vault_stats error: {e}")
        return {"total_jobs": 0, "last_scrape": "Error"}

    finally:
        if conn:
            release_db_connection(conn)


# ---- TOOL DECLARATIONS ------------------------------------------

TOOL_DECLARATIONS = [
    {
        "name": "search_jobs",
        "description": (
            "Search Nigerian job listings by city or region. "
            "Use this when the user mentions a specific location like Lagos, Abuja, "
            "Kaduna, Port Harcourt, Kano, or Remote. "
            "Returns job title, company, location, salary range, and application URL."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City or region to search e.g. Lagos, Abuja, Remote",
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of results to return, default 5, max 20",
                },
            },
            "required": ["location"],
        },
    },
    {
        "name": "get_latest_jobs",
        "description": (
            "Returns the most recently scraped Nigerian job listings. "
            "Use this when the user asks for latest jobs, recent openings, "
            "or doesn't specify a location."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Number of jobs to return, default 5",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_jobs_by_keyword",
        "description": (
            "Search jobs by job title keyword. "
            "Use this when user asks for a specific type of job "
            "e.g. 'software engineer jobs', 'accounting roles', 'manager positions'. "
            "Searches the job title field."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "Job title keyword e.g. engineer, accountant, manager",
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of results, default 10",
                },
            },
            "required": ["keyword"],
        },
    },
    {
        "name": "get_vault_stats",
        "description": (
            "Returns statistics about the jobs database — "
            "total number of jobs and when the data was last updated. "
            "Use when user asks how many jobs are available or when data was scraped."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
]

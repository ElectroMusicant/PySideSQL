from PySide6.QtCore import QObject, Signal
from dataclasses import dataclass, field
import asyncpg
import asyncio

__all__ = ("AuthData", "get_pool", "init_pool",
        "close_pool", "fetch_schema", "db_events",
        "query_events", "pool_is_running")

_pool: asyncpg.Pool | None = None

_queue = asyncio.Queue()

SCHEMA_LIST_QUERY = """
            SELECT c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = $1
              AND c.relkind = 'r'
              AND NOT c.relname LIKE 'pg_%'
        """

@dataclass(frozen=True)
class AuthData:
    password:str
    database:str|None = field(default=None)
    host:str = field(default="127.0.0.1")
    port:int = field(default=5432)
    login:str = field(default="postgres")

class DBEvents(QObject):
    pool_initializing = Signal()
    pool_ready = Signal()
    pool_failed = Signal(str, str)
    pool_closed = Signal()

class QueryEvents(QObject):
    schema_list = Signal(tuple)
    select_result = Signal(tuple)
    query_failed = Signal(str, str)

db_events = DBEvents()
query_events = QueryEvents()

def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Connection pool not initialized")
    return _pool

def pool_is_running() -> bool:
    return _pool is not None

async def init_pool(auth: AuthData) -> bool:
    """Create connection pool at application startup"""
    global _pool
    status:bool = False
    try:
        db_events.pool_initializing.emit()
        _old_pool = _pool
        _pool = await asyncpg.create_pool(
            password=auth.password,
            database=auth.database,
            host=auth.host,
            port=auth.port,
            user=auth.login,

            min_size=2,
            max_size=10,
            command_timeout=10,
        )

        db_events.pool_ready.emit()
        status = True
        if _old_pool:
            await _old_pool.close()
    except asyncpg.PostgresError as e:
        # Auth failure, database does not exist, etc.
        db_events.pool_failed.emit(f"Database error:\n{e}", type(e).__name__)
    except (OSError, TimeoutError) as e:
        # Connection refused, DNS failure, timeout
        db_events.pool_failed.emit(
            f"Cannot reach database:\n{e}", type(e).__name__
        )
    except Exception as e:
        # Anything else — still surface through the signal
        db_events.pool_failed.emit(f"Unexpected error:\n{e}", type(e).__name__)
    return status

async def close_pool() -> None:
    """Close connection pool when application exits"""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        db_events.pool_closed.emit()

async def fetch_data(table_name:str) -> tuple|None:
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(f'SELECT * FROM public."{table_name}"')
            query_events.select_result.emit(rows)
            return tuple(rows)
    except asyncpg.PostgresError as e:
        # Auth failure, database does not exist, etc.
        query_events.query_failed.emit(f"Query error:\n{e}", type(e).__name__)
    except (OSError, TimeoutError) as e:
        # Connection refused, DNS failure, timeout
        query_events.query_failed.emit(
            f"Cannot reach database:\n{e}", type(e).__name__
        )
    except Exception as e:
        # Anything else — still surface through the signal
        query_events.query_failed.emit(f"Unexpected error:\n{e}", type(e).__name__)

async def fetch_schema() -> tuple | None:
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(SCHEMA_LIST_QUERY, "public")
            result = tuple(r["relname"] for r in rows)
            query_events.schema_list.emit(result)
            return result
    except asyncpg.PostgresError as e:
        # Auth failure, database does not exist, etc.
        query_events.query_failed.emit(f"Query error:\n{e}", type(e).__name__)
    except (OSError, TimeoutError) as e:
        # Connection refused, DNS failure, timeout
        query_events.query_failed.emit(
            f"Cannot reach database:\n{e}", type(e).__name__
        )
    except Exception as e:
        # Anything else — still surface through the signal
        query_events.query_failed.emit(f"Unexpected error:\n{e}", type(e).__name__)

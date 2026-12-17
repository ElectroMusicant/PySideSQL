from typing import Any
from PySide6.QtCore import QObject, Signal
from dataclasses import dataclass, field
from decimal import Decimal
import asyncpg
import asyncio

from . import app

__all__ = ("AuthData", "get_pool", "init_pool",
        "close_pool", "fetch_schema", "db_events",
        "insert_row", "update_row"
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

PRIMARY_KEY_QUERY = """
    SELECT kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
        ON tc.constraint_name = kcu.constraint_name
        AND tc.table_schema = kcu.table_schema
    WHERE tc.table_schema = 'public'
        AND tc.table_name = $1
        AND tc.constraint_type = 'PRIMARY KEY'
    ORDER BY kcu.ordinal_position
"""

_column_types_cache: dict[str, dict[str, str]] = {}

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
    select_result = Signal(str, tuple, tuple)
    query_failed = Signal(str, str)
    insert_success = Signal(str)
    update_success = Signal(str)

db_events = DBEvents()
query_events = QueryEvents()

_column_types_cache: dict[str, dict[str, str]] = {}

async def _load_column_types(conn: asyncpg.Pool, table_name: str) -> dict[str, str]:
    global _column_types_cache
    """Return {column: data_type} for the table, cached by table name."""
    if table_name in _column_types_cache:
        return _column_types_cache[table_name]
    rows = await conn.fetch(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = $1
        """,
        table_name,
    )
    mapping = {r["column_name"]: r["data_type"] for r in rows}
    _column_types_cache[table_name] = mapping
    return mapping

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
    global _pool, _column_types_cache
    if _pool:
        await _pool.close()
        _pool = None
        db_events.pool_closed.emit()
        _column_types_cache.clear()

async def fetch_data(table_name:str) -> tuple|None:
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(f'SELECT * FROM public."{table_name}"')
            pk_rows = await conn.fetch(PRIMARY_KEY_QUERY, table_name)
        result = tuple(rows)
        pk_columns = tuple(r["column_name"] for r in pk_rows)
        query_events.select_result.emit(table_name, result, pk_columns)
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

async def insert_row(table_name: str, data: dict) -> bool:
    """INSERT one row. Emits insert_success on success."""
    if not data:
        query_events.query_failed.emit("No data to insert", "ValueError")
        return False
    try:
        pool = get_pool()
        columns = list(data.keys())
        column_types = await _load_column_types(pool, table_name)
        placeholders = ", ".join(f"${i}" for i in range(1, len(columns) + 1))
        col_list = ", ".join(f'"{c}"' for c in columns)
        sql = (
            f'INSERT INTO public."{table_name}" '
            f'({col_list}) VALUES ({placeholders})'
        )
        async with pool.acquire() as conn:
            await conn.execute(sql, *(app.decode_str(val, column_types[col]) for col, val in data.items()))
        query_events.insert_success.emit(table_name)
        return True
    except Exception as e:
        query_events.query_failed.emit(f"Query error:\n{e}", type(e).__name__)
        return False

async def update_row(table_name: str, data: dict, where: dict) -> bool:
    """UPDATE rows matching `where`. Emits update_success on success."""
    if not data or not where:
        query_events.query_failed.emit("Empty update or where clause", "ValueError")
        return False
    try:
        pool = get_pool()
        column_types = await _load_column_types(pool, table_name)
        args: dict[str, Any] = {}
        set_parts: list[str] = []
        i = 1
        for col, val in data.items():
            set_parts.append(f'"{col}" = ${i}')
            args[col] = val
            i += 1
        where_parts: list[str] = []
        for col, val in where.items():
            where_parts.append(f'"{col}" = ${i}')
            args[col] = val
            i += 1
        sql = (
            f'UPDATE public."{table_name}" '
            f'SET {", ".join(set_parts)} '
            f'WHERE {" AND ".join(where_parts)}'
        )
        async with pool.acquire() as conn:
            await conn.execute(sql, *(app.decode_str(val, column_types[col]) for col, val in args.items()))
        query_events.update_success.emit(table_name)
        return True
    except Exception as e:
        query_events.query_failed.emit(f"Query error:\n{e}", type(e).__name__)
        return False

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

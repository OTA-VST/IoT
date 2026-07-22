"""
Database maintenance script — runs nightly to:
  1. Pre-create next month's partition (when partitioning is enabled)
  2. Drop partitions older than RETENTION_MONTHS (TTL)
  3. Delete old inspection_alerts rows older than RETENTION_DAYS
  4. VACUUM ANALYZE inspection_results for query planner freshness

Environment variables:
  POSTGRES_HOST        (default: postgres)
  POSTGRES_PORT        (default: 5432)
  POSTGRES_DB          (default: iotdb)
  POSTGRES_USER        (default: iot)
  POSTGRES_PASSWORD    (required)
  RETENTION_MONTHS     (default: 24)  -- partitions older than N months are dropped
  RETENTION_DAYS       (default: 365) -- alert rows older than N days are deleted
  PARTITIONED          (default: false) -- set "true" if 002_partitioning.sql was applied
  DRY_RUN              (default: false) -- print SQL without executing
"""
import logging
import os
import sys

import psycopg2
from psycopg2.extensions import connection as PgConn

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

DB_CFG = {
    "host":     os.getenv("POSTGRES_HOST", "postgres"),
    "port":     int(os.getenv("POSTGRES_PORT", "5432")),
    "dbname":   os.getenv("POSTGRES_DB", "iotdb"),
    "user":     os.getenv("POSTGRES_USER", "iot"),
    "password": os.getenv("POSTGRES_PASSWORD", ""),
}

RETENTION_MONTHS:  int  = int(os.getenv("RETENTION_MONTHS", "24"))
RETENTION_DAYS:    int  = int(os.getenv("RETENTION_DAYS",   "365"))
IS_PARTITIONED:    bool = os.getenv("PARTITIONED", "false").lower() == "true"
DRY_RUN:           bool = os.getenv("DRY_RUN", "false").lower() == "true"


def _exec(conn: PgConn, sql: str, label: str) -> int:
    if DRY_RUN:
        log.info("[DRY RUN] %s: %s", label, sql.strip())
        return 0
    with conn.cursor() as cur:
        cur.execute(sql)
        result = cur.fetchone()
        count = result[0] if result else 0
        log.info("%s → %d rows/partitions affected", label, count)
        return count


def run_maintenance() -> None:
    log.info(
        "Starting maintenance  partitioned=%s  retain_months=%d  retain_days=%d  dry_run=%s",
        IS_PARTITIONED, RETENTION_MONTHS, RETENTION_DAYS, DRY_RUN,
    )

    conn = psycopg2.connect(**DB_CFG)
    conn.autocommit = True

    try:
        if IS_PARTITIONED:
            # Ensure next month partition exists before data arrives
            _exec(conn, "SELECT create_next_month_partition()", "create_next_month_partition")
            # Drop partitions older than RETENTION_MONTHS
            _exec(
                conn,
                f"SELECT drop_old_partitions({RETENTION_MONTHS})",
                f"drop_old_partitions({RETENTION_MONTHS}mo)",
            )
        else:
            # Plain table: DELETE old rows directly
            deleted = 0
            if not DRY_RUN:
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM inspection_results "
                        "WHERE timestamp_inferred < NOW() - INTERVAL %s",
                        (f"{RETENTION_MONTHS * 30} days",),
                    )
                    deleted = cur.rowcount
            log.info("Deleted %d old inspection_results rows (plain table mode)", deleted)

        # Always: clean up old alert rows
        _exec(
            conn,
            f"SELECT cleanup_old_alerts({RETENTION_DAYS})",
            f"cleanup_old_alerts({RETENTION_DAYS}d)",
        )

        # Refresh planner statistics
        if not DRY_RUN:
            with conn.cursor() as cur:
                cur.execute("VACUUM ANALYZE inspection_results")
                cur.execute("VACUUM ANALYZE inspection_alerts")
            log.info("VACUUM ANALYZE complete")

    finally:
        conn.close()

    log.info("Maintenance finished successfully")


if __name__ == "__main__":
    try:
        run_maintenance()
    except Exception as exc:
        log.error("Maintenance failed: %s", exc, exc_info=True)
        sys.exit(1)

from contextlib import contextmanager
from pathlib import Path
import sqlite3


class AuditTrailService:
    SOURCE_TABLES = (
        "patients",
        "doctors",
        "appointments",
        "medicines",
        "nurses",
        "beds",
        "admissions",
        "invoices",
        "invoice_payments",
        "patient_allergies",
        "appointment_waitlist",
        "medical_records",
        "lab_tests"
    )
    ACTIONS = ("CREATE", "UPDATE", "DELETE")
    TRIGGER_EVENTS = (
        ("CREATE", "INSERT", "NEW"),
        ("UPDATE", "UPDATE", "NEW"),
        ("DELETE", "DELETE", "OLD")
    )

    def __init__(self, database_path=None):
        self.database_path = Path(database_path) if database_path else Path(__file__).with_name("hospital.db")

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    occurred_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_log_occurred_at
                ON audit_log(occurred_at)
            """)

            tables = {
                row["name"] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }

            for table in self.SOURCE_TABLES:
                if table not in tables:
                    continue

                columns = {
                    row["name"] for row in connection.execute(
                        f'PRAGMA table_info("{table}")'
                    ).fetchall()
                }
                if "id" not in columns:
                    continue

                for action, event, record in self.TRIGGER_EVENTS:
                    trigger_name = f"audit_{table}_{action.lower()}"
                    connection.execute(f"""
                        CREATE TRIGGER IF NOT EXISTS "{trigger_name}"
                        AFTER {event} ON "{table}"
                        BEGIN
                            INSERT INTO audit_log
                                (entity_type, entity_id, action, occurred_at)
                            VALUES (
                                '{table}',
                                {record}.id,
                                '{action}',
                                datetime('now', 'localtime')
                            );
                        END
                    """)

    def get_summary(self):
        with self._connection() as connection:
            row = connection.execute("""
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN action = 'CREATE' THEN 1 ELSE 0 END), 0) AS created,
                       COALESCE(SUM(CASE WHEN action = 'UPDATE' THEN 1 ELSE 0 END), 0) AS updated,
                       COALESCE(SUM(CASE WHEN action = 'DELETE' THEN 1 ELSE 0 END), 0) AS deleted,
                       COALESCE(SUM(
                           CASE WHEN date(occurred_at) = date('now', 'localtime')
                                THEN 1 ELSE 0 END
                       ), 0) AS today
                FROM audit_log
            """).fetchone()
            return dict(row)

    def list_events(self, entity_type=None, action=None, limit=200):
        limit = max(1, min(int(limit), 1000))
        conditions = []
        parameters = []

        if entity_type in self.SOURCE_TABLES:
            conditions.append("entity_type = ?")
            parameters.append(entity_type)

        if action in self.ACTIONS:
            conditions.append("action = ?")
            parameters.append(action)

        sql = """
            SELECT id, entity_type, entity_id, action, occurred_at
            FROM audit_log
        """
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY id DESC LIMIT ?"
        parameters.append(limit)

        with self._connection() as connection:
            rows = connection.execute(sql, parameters).fetchall()
            return [dict(row) for row in rows]
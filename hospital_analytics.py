from contextlib import contextmanager
from pathlib import Path
import sqlite3


class HospitalAnalytics:
    def __init__(self, database_path=None):
        self.database_path = Path(database_path) if database_path else Path(__file__).with_name("hospital.db")

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _table_exists(connection, table_name):
        return connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,)
        ).fetchone() is not None

    def get_overview(self):
        overview = {
            "patients": 0,
            "doctors": 0,
            "appointments": 0,
            "scheduled_appointments": 0,
            "completed_appointments": 0,
            "cancelled_appointments": 0,
            "beds": 0,
            "occupied_beds": 0,
            "available_beds": 0,
            "active_admissions": 0,
            "invoices": 0,
            "total_invoiced": 0.0,
            "total_paid": 0.0,
            "outstanding_balance": 0.0,
            "overdue_invoices": 0
        }

        with self._connection() as connection:
            for table in ("patients", "doctors"):
                if self._table_exists(connection, table):
                    overview[table] = connection.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    ).fetchone()[0]

            if self._table_exists(connection, "appointments"):
                row = connection.execute("""
                    SELECT COUNT(*) AS total,
                           COALESCE(SUM(CASE WHEN status = 'Scheduled' THEN 1 ELSE 0 END), 0) AS scheduled,
                           COALESCE(SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END), 0) AS completed,
                           COALESCE(SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END), 0) AS cancelled
                    FROM appointments
                """).fetchone()
                overview.update({
                    "appointments": row["total"],
                    "scheduled_appointments": row["scheduled"],
                    "completed_appointments": row["completed"],
                    "cancelled_appointments": row["cancelled"]
                })

            if self._table_exists(connection, "beds"):
                overview["beds"] = connection.execute(
                    "SELECT COUNT(*) FROM beds"
                ).fetchone()[0]
                if self._table_exists(connection, "admissions"):
                    row = connection.execute("""
                        SELECT COUNT(DISTINCT bed_id) AS occupied,
                               COUNT(*) AS active
                        FROM admissions
                        WHERE discharged_at IS NULL
                    """).fetchone()
                    overview["occupied_beds"] = row["occupied"]
                    overview["active_admissions"] = row["active"]
                overview["available_beds"] = max(
                    overview["beds"] - overview["occupied_beds"], 0
                )

            if self._table_exists(connection, "invoices"):
                row = connection.execute("""
                    SELECT COUNT(*) AS invoice_count,
                           COALESCE(SUM(total_amount), 0) AS invoiced,
                           COALESCE(SUM(paid_amount), 0) AS paid,
                           COALESCE(SUM(total_amount - paid_amount), 0) AS balance,
                           COALESCE(SUM(
                               CASE WHEN paid_amount < total_amount
                                    AND due_date < date('now', 'localtime')
                                    THEN 1 ELSE 0 END
                           ), 0) AS overdue
                    FROM invoices
                """).fetchone()
                overview.update({
                    "invoices": row["invoice_count"],
                    "total_invoiced": row["invoiced"],
                    "total_paid": row["paid"],
                    "outstanding_balance": row["balance"],
                    "overdue_invoices": row["overdue"]
                })

        return overview

    def get_appointment_breakdown(self):
        with self._connection() as connection:
            if not self._table_exists(connection, "appointments"):
                return []
            rows = connection.execute("""
                SELECT status, COUNT(*) AS total
                FROM appointments
                GROUP BY status
                ORDER BY total DESC, status
            """).fetchall()
            return [dict(row) for row in rows]

    def get_monthly_collections(self, limit=6):
        limit = max(1, min(int(limit), 24))
        with self._connection() as connection:
            if not self._table_exists(connection, "invoice_payments"):
                return []
            rows = connection.execute("""
                SELECT substr(paid_at, 1, 7) AS month,
                       COUNT(*) AS payment_count,
                       COALESCE(SUM(amount), 0) AS collected
                FROM invoice_payments
                GROUP BY substr(paid_at, 1, 7)
                ORDER BY month DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(row) for row in reversed(rows)]

    def get_doctor_activity(self, limit=5):
        limit = max(1, min(int(limit), 20))
        with self._connection() as connection:
            if not self._table_exists(connection, "doctors") or not self._table_exists(connection, "appointments"):
                return []
            rows = connection.execute("""
                SELECT doctors.name AS doctor_name,
                       doctors.specialization,
                       COUNT(appointments.id) AS appointment_count,
                       COALESCE(SUM(
                           CASE WHEN appointments.status = 'Scheduled' THEN 1 ELSE 0 END
                       ), 0) AS scheduled_count
                FROM doctors
                LEFT JOIN appointments ON appointments.doctor_id = doctors.id
                GROUP BY doctors.id, doctors.name, doctors.specialization
                ORDER BY appointment_count DESC, doctors.name
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(row) for row in rows]
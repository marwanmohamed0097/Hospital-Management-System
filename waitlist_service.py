from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
import sqlite3


class WaitlistValidationError(ValueError):
    pass


class WaitlistService:
    STATUSES = ("Waiting", "Contacted", "Scheduled", "Cancelled")
    PRIORITIES = ("Normal", "Urgent")

    def __init__(self, database_path=None):
        self.database_path = Path(database_path) if database_path else Path(__file__).with_name("hospital.db")

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self):
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS appointment_waitlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL,
                    doctor_id INTEGER,
                    preferred_date TEXT NOT NULL,
                    priority TEXT NOT NULL CHECK (priority IN ('Normal', 'Urgent')),
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Waiting'
                        CHECK (status IN ('Waiting', 'Contacted', 'Scheduled', 'Cancelled')),
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                    FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE SET NULL
                )
            """)

    def get_form_options(self):
        with self._connection() as connection:
            patients = connection.execute(
                "SELECT id, name FROM patients ORDER BY name"
            ).fetchall()
            doctors = connection.execute(
                "SELECT id, name, specialization FROM doctors ORDER BY name"
            ).fetchall()
            return [dict(row) for row in patients], [dict(row) for row in doctors]

    def list_entries(self, status=None):
        with self._connection() as connection:
            sql = """
                SELECT appointment_waitlist.id,
                       appointment_waitlist.patient_id,
                       appointment_waitlist.doctor_id,
                       appointment_waitlist.preferred_date,
                       appointment_waitlist.priority,
                       appointment_waitlist.notes,
                       appointment_waitlist.status,
                       appointment_waitlist.created_at,
                       patients.name AS patient_name,
                       doctors.name AS doctor_name,
                       doctors.specialization
                FROM appointment_waitlist
                JOIN patients ON patients.id = appointment_waitlist.patient_id
                LEFT JOIN doctors ON doctors.id = appointment_waitlist.doctor_id
            """
            parameters = ()
            if status in self.STATUSES:
                sql += " WHERE appointment_waitlist.status = ?"
                parameters = (status,)
            sql += """
                ORDER BY CASE appointment_waitlist.priority
                    WHEN 'Urgent' THEN 0 ELSE 1 END,
                    appointment_waitlist.preferred_date,
                    appointment_waitlist.created_at
            """
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

    def add_entry(self, patient_id, doctor_id, preferred_date, priority, notes):
        try:
            patient_id = int(patient_id)
            doctor_id = int(doctor_id) if doctor_id else None
        except (TypeError, ValueError):
            raise WaitlistValidationError("Select a valid patient and doctor.")

        try:
            parsed_date = datetime.strptime(preferred_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise WaitlistValidationError("Enter a valid preferred date.")

        if parsed_date < date.today():
            raise WaitlistValidationError("Preferred date cannot be in the past.")
        if priority not in self.PRIORITIES:
            raise WaitlistValidationError("Select a valid priority.")
        notes = (notes or "").strip()
        if len(notes) > 500:
            raise WaitlistValidationError("Notes must be 500 characters or fewer.")

        with self._connection() as connection:
            if connection.execute(
                "SELECT id FROM patients WHERE id = ?", (patient_id,)
            ).fetchone() is None:
                raise WaitlistValidationError("The selected patient was not found.")
            if doctor_id is not None and connection.execute(
                "SELECT id FROM doctors WHERE id = ?", (doctor_id,)
            ).fetchone() is None:
                raise WaitlistValidationError("The selected doctor was not found.")

            connection.execute("""
                INSERT INTO appointment_waitlist
                    (patient_id, doctor_id, preferred_date, priority, notes)
                VALUES (?, ?, ?, ?, ?)
            """, (patient_id, doctor_id, parsed_date.isoformat(), priority, notes))

    def update_status(self, entry_id, status):
        if status not in self.STATUSES:
            raise WaitlistValidationError("Select a valid status.")
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE appointment_waitlist SET status = ? WHERE id = ?",
                (status, entry_id)
            )
            return cursor.rowcount == 1

    def delete_entry(self, entry_id):
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM appointment_waitlist WHERE id = ?",
                (entry_id,)
            )
            return cursor.rowcount == 1
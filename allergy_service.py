from contextlib import contextmanager
from pathlib import Path
import sqlite3


class AllergyValidationError(ValueError):
    pass


class AllergyService:
    SEVERITIES = ("Mild", "Moderate", "Severe", "Life-threatening")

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
                CREATE TABLE IF NOT EXISTS patient_allergies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL,
                    allergen TEXT NOT NULL,
                    reaction TEXT NOT NULL,
                    severity TEXT NOT NULL
                        CHECK (severity IN ('Mild', 'Moderate', 'Severe', 'Life-threatening')),
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
                )
            """)

    def get_patients(self):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, name FROM patients ORDER BY name"
            ).fetchall()
            return [dict(row) for row in rows]

    def list_allergies(self, patient_id=None):
        with self._connection() as connection:
            sql = """
                SELECT patient_allergies.id,
                       patient_allergies.patient_id,
                       patient_allergies.allergen,
                       patient_allergies.reaction,
                       patient_allergies.severity,
                       patient_allergies.notes,
                       patient_allergies.created_at,
                       patient_allergies.updated_at,
                       patients.name AS patient_name
                FROM patient_allergies
                JOIN patients ON patients.id = patient_allergies.patient_id
            """
            parameters = ()
            if patient_id is not None:
                sql += " WHERE patient_allergies.patient_id = ?"
                parameters = (patient_id,)
            sql += " ORDER BY patients.name, patient_allergies.severity DESC, patient_allergies.allergen"
            rows = connection.execute(sql, parameters).fetchall()
            return [dict(row) for row in rows]

    def _validate(self, patient_id, allergen, reaction, severity, notes):
        try:
            patient_id = int(patient_id)
        except (TypeError, ValueError):
            raise AllergyValidationError("Select a valid patient.")

        allergen = (allergen or "").strip()
        reaction = (reaction or "").strip()
        severity = (severity or "").strip()
        notes = (notes or "").strip()

        if not allergen or len(allergen) > 100:
            raise AllergyValidationError("Enter an allergen of 1 to 100 characters.")
        if not reaction or len(reaction) > 200:
            raise AllergyValidationError("Enter a reaction of 1 to 200 characters.")
        if severity not in self.SEVERITIES:
            raise AllergyValidationError("Select a valid severity.")
        if len(notes) > 500:
            raise AllergyValidationError("Notes must be 500 characters or fewer.")

        return patient_id, allergen, reaction, severity, notes

    def add_allergy(self, patient_id, allergen, reaction, severity, notes=""):
        values = self._validate(patient_id, allergen, reaction, severity, notes)
        with self._connection() as connection:
            if connection.execute(
                "SELECT id FROM patients WHERE id = ?", (values[0],)
            ).fetchone() is None:
                raise AllergyValidationError("The selected patient was not found.")
            connection.execute("""
                INSERT INTO patient_allergies
                    (patient_id, allergen, reaction, severity, notes)
                VALUES (?, ?, ?, ?, ?)
            """, values)

    def update_allergy(self, allergy_id, patient_id, allergen, reaction, severity, notes=""):
        values = self._validate(patient_id, allergen, reaction, severity, notes)
        with self._connection() as connection:
            if connection.execute(
                "SELECT id FROM patients WHERE id = ?", (values[0],)
            ).fetchone() is None:
                raise AllergyValidationError("The selected patient was not found.")
            cursor = connection.execute("""
                UPDATE patient_allergies
                SET patient_id = ?, allergen = ?, reaction = ?, severity = ?,
                    notes = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
            """, (*values, allergy_id))
            return cursor.rowcount == 1

    def delete_allergy(self, allergy_id):
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM patient_allergies WHERE id = ?",
                (allergy_id,)
            )
            return cursor.rowcount == 1
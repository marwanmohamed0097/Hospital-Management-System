from flask import Blueprint, render_template, request, redirect, url_for
import os
import sqlite3

beds_bp = Blueprint("beds", __name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def prepare_bed_tables():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS beds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ward TEXT NOT NULL,
                bed_number TEXT NOT NULL,
                UNIQUE (ward, bed_number)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                patient_name TEXT NOT NULL,
                bed_id INTEGER NOT NULL,
                admitted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                discharged_at TEXT,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE SET NULL,
                FOREIGN KEY (bed_id) REFERENCES beds(id) ON DELETE RESTRICT
            )
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_admission_per_bed
            ON admissions(bed_id)
            WHERE discharged_at IS NULL
        """)


@beds_bp.before_request
def initialize_bed_tables():
    prepare_bed_tables()


@beds_bp.route("/beds", methods=["GET", "POST"])
def bed_list():
    if request.method == "POST":
        ward = request.form.get("ward", "").strip()
        bed_number = request.form.get("bed_number", "").strip()

        if not ward or not bed_number:
            return redirect(url_for("beds.bed_list", message="missing_bed"))

        try:
            with get_connection() as connection:
                connection.execute(
                    "INSERT INTO beds (ward, bed_number) VALUES (?, ?)",
                    (ward, bed_number)
                )
        except sqlite3.IntegrityError:
            return redirect(url_for("beds.bed_list", message="duplicate_bed"))

        return redirect(url_for("beds.bed_list", message="bed_added"))

    with get_connection() as connection:
        beds = connection.execute("""
            SELECT beds.id,
                   beds.ward,
                   beds.bed_number,
                   admissions.id AS admission_id,
                   admissions.patient_name,
                   admissions.admitted_at,
                   CASE
                       WHEN admissions.id IS NULL THEN 'Available'
                       ELSE 'Occupied'
                   END AS status
            FROM beds
            LEFT JOIN admissions
                ON admissions.bed_id = beds.id
                AND admissions.discharged_at IS NULL
            ORDER BY beds.ward, beds.bed_number
        """).fetchall()

        patients = connection.execute(
            "SELECT id, name FROM patients ORDER BY name"
        ).fetchall()

        admissions = connection.execute("""
            SELECT admissions.id,
                   admissions.patient_name,
                   beds.ward,
                   beds.bed_number,
                   admissions.admitted_at,
                   admissions.discharged_at
            FROM admissions
            JOIN beds ON beds.id = admissions.bed_id
            ORDER BY admissions.id DESC
            LIMIT 25
        """).fetchall()

    messages = {
        "missing_bed": "Enter both a ward and bed number.",
        "duplicate_bed": "That bed already exists in this ward.",
        "bed_added": "Bed added successfully.",
        "missing_selection": "Select a patient and an available bed.",
        "bed_unavailable": "That bed is no longer available.",
        "patient_missing": "The selected patient was not found.",
        "admitted": "Patient admitted successfully.",
        "discharged": "Patient discharged successfully.",
        "admission_missing": "No active admission was found."
    }

    message_code = request.args.get("message", "")
    return render_template(
        "beds.html",
        beds=beds,
        patients=patients,
        admissions=admissions,
        error=messages.get(message_code) if message_code in (
            "missing_bed",
            "duplicate_bed",
            "missing_selection",
            "bed_unavailable",
            "patient_missing",
            "admission_missing"
        ) else None,
        success=messages.get(message_code) if message_code in (
            "bed_added",
            "admitted",
            "discharged"
        ) else None
    )


@beds_bp.route("/admissions", methods=["POST"])
def admit_patient():
    patient_id = request.form.get("patient_id", type=int)
    bed_id = request.form.get("bed_id", type=int)

    if not patient_id or not bed_id:
        return redirect(url_for("beds.bed_list", message="missing_selection"))

    try:
        with get_connection() as connection:
            patient = connection.execute(
                "SELECT id, name FROM patients WHERE id = ?",
                (patient_id,)
            ).fetchone()

            if patient is None:
                return redirect(url_for("beds.bed_list", message="patient_missing"))

            bed = connection.execute("""
                SELECT beds.id
                FROM beds
                WHERE beds.id = ?
                  AND NOT EXISTS (
                      SELECT 1
                      FROM admissions
                      WHERE admissions.bed_id = beds.id
                        AND admissions.discharged_at IS NULL
                  )
            """, (bed_id,)).fetchone()

            if bed is None:
                return redirect(url_for("beds.bed_list", message="bed_unavailable"))

            connection.execute(
                "INSERT INTO admissions (patient_id, patient_name, bed_id) VALUES (?, ?, ?)",
                (patient["id"], patient["name"], bed["id"])
            )
    except sqlite3.IntegrityError:
        return redirect(url_for("beds.bed_list", message="bed_unavailable"))

    return redirect(url_for("beds.bed_list", message="admitted"))


@beds_bp.route("/admissions/<int:admission_id>/discharge", methods=["POST"])
def discharge_patient(admission_id):
    with get_connection() as connection:
        admission = connection.execute(
            "SELECT id FROM admissions WHERE id = ? AND discharged_at IS NULL",
            (admission_id,)
        ).fetchone()

        if admission is None:
            return redirect(url_for("beds.bed_list", message="admission_missing"))

        connection.execute(
            "UPDATE admissions SET discharged_at = datetime('now', 'localtime') WHERE id = ?",
            (admission_id,)
        )

    return redirect(url_for("beds.bed_list", message="discharged"))

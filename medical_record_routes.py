from flask import Blueprint, render_template, request, redirect, url_for, send_file
import csv
import io
import os
import re
import sqlite3

medical_records_bp = Blueprint("medical_records", __name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")
CATEGORIES = ("Consultation", "Diagnosis", "Vital Signs", "Lab Result", "Other")


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def prepare_medical_record_table():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS medical_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                patient_name TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT NOT NULL,
                temperature REAL,
                pulse INTEGER,
                blood_pressure TEXT,
                recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
        """)


@medical_records_bp.before_request
def initialize_medical_record_table():
    prepare_medical_record_table()


@medical_records_bp.route("/medical-records", methods=["GET", "POST"])
def record_list():
    error = None
    values = {}
    message = request.args.get("message", "")
    success = "Medical record saved." if message == "saved" else None

    if request.method == "POST":
        values = {
            "patient_id": request.form.get("patient_id", "").strip(),
            "category": request.form.get("category", "").strip(),
            "title": request.form.get("title", "").strip(),
            "details": request.form.get("details", "").strip(),
            "temperature": request.form.get("temperature", "").strip(),
            "pulse": request.form.get("pulse", "").strip(),
            "blood_pressure": request.form.get("blood_pressure", "").strip()
        }

        if not all(values[key] for key in ("patient_id", "category", "title", "details")):
            error = "Complete the patient, category, title, and details fields."
        elif values["category"] not in CATEGORIES:
            error = "Select a valid record category."

        temperature = None
        pulse = None

        if error is None and values["temperature"]:
            try:
                temperature = float(values["temperature"])
                if not 30 <= temperature <= 45:
                    error = "Temperature must be between 30 and 45."
            except ValueError:
                error = "Temperature must be a number."

        if error is None and values["pulse"]:
            try:
                pulse = int(values["pulse"])
                if not 20 <= pulse <= 250:
                    error = "Pulse must be between 20 and 250."
            except ValueError:
                error = "Pulse must be a whole number."

        if error is None and values["blood_pressure"]:
            if not re.fullmatch(r"\d{2,3}/\d{2,3}", values["blood_pressure"]):
                error = "Blood pressure must use the format 120/80."

        if error is None:
            try:
                patient_id = int(values["patient_id"])
            except ValueError:
                patient_id = 0

            with get_connection() as connection:
                patient = connection.execute(
                    "SELECT id, name FROM patients WHERE id = ?",
                    (patient_id,)
                ).fetchone()

                if patient is None:
                    error = "Select an existing patient."
                else:
                    connection.execute("""
                        INSERT INTO medical_records (
                            patient_id, patient_name, category, title, details,
                            temperature, pulse, blood_pressure
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        patient["id"],
                        patient["name"],
                        values["category"],
                        values["title"],
                        values["details"],
                        temperature,
                        pulse,
                        values["blood_pressure"] or None
                    ))

            if error is None:
                return redirect(url_for("medical_records.record_list", message="saved"))

    search_query = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()

    conditions = []
    parameters = []

    if search_query:
        pattern = f"%{search_query}%"
        conditions.append("(patient_name LIKE ? OR title LIKE ? OR details LIKE ?)")
        parameters.extend((pattern, pattern, pattern))

    if selected_category in CATEGORIES:
        conditions.append("category = ?")
        parameters.append(selected_category)
    else:
        selected_category = ""

    query = "SELECT * FROM medical_records"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY recorded_at DESC, id DESC LIMIT 100"

    with get_connection() as connection:
        patients = connection.execute(
            "SELECT id, name FROM patients ORDER BY name"
        ).fetchall()
        records = connection.execute(query, parameters).fetchall()

    return render_template(
        "medical_records.html",
        patients=patients,
        records=records,
        categories=CATEGORIES,
        error=error,
        success=success,
        values=values,
        search_query=search_query,
        selected_category=selected_category
    )


@medical_records_bp.route("/medical-records/export.csv")
def export_records():
    with get_connection() as connection:
        records = connection.execute("""
            SELECT id, patient_name, category, title, details,
                   temperature, pulse, blood_pressure, recorded_at
            FROM medical_records
            ORDER BY recorded_at DESC, id DESC
        """).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Patient", "Category", "Title", "Details",
        "Temperature", "Pulse", "Blood Pressure", "Recorded At"
    ])

    for record in records:
        writer.writerow([
            record["id"],
            record["patient_name"],
            record["category"],
            record["title"],
            record["details"],
            record["temperature"],
            record["pulse"],
            record["blood_pressure"],
            record["recorded_at"]
        ])

    file_data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="medical_records.csv"
    )

from flask import Blueprint, render_template, request, redirect, url_for
import os
import sqlite3

nurses_bp = Blueprint("nurses", __name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


@nurses_bp.before_request
def prepare_nurse_table():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS nurses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                shift TEXT NOT NULL
            )
        """)


@nurses_bp.route("/nurses", methods=["GET", "POST"])
def nurse_list():
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        department = request.form.get("department", "").strip()
        shift = request.form.get("shift", "").strip()

        if not all([name, department, shift]):
            error = "Please complete all fields."
        else:
            with get_connection() as connection:
                connection.execute(
                    "INSERT INTO nurses (name, department, shift) VALUES (?, ?, ?)",
                    (name, department, shift)
                )
            return redirect(url_for("nurses.nurse_list"))

    with get_connection() as connection:
        nurses = connection.execute(
            "SELECT * FROM nurses ORDER BY name"
        ).fetchall()

    return render_template("nurses.html", nurses=nurses, error=error)


@nurses_bp.route("/nurses/<int:nurse_id>/delete", methods=["POST"])
def delete_nurse(nurse_id):
    with get_connection() as connection:
        connection.execute("DELETE FROM nurses WHERE id = ?", (nurse_id,))

    return redirect(url_for("nurses.nurse_list"))

@nurses_bp.route("/nurses/search", methods=["GET"])
def nurse_search():
    search_query = request.args.get("q", "").strip()
    selected_shift = request.args.get("shift", "").strip()

    conditions = []
    parameters = []

    if search_query:
        pattern = f"%{search_query}%"
        conditions.append("(name LIKE ? OR department LIKE ?)")
        parameters.extend([pattern, pattern])

    if selected_shift in ("Morning", "Evening", "Night"):
        conditions.append("shift = ?")
        parameters.append(selected_shift)
    else:
        selected_shift = ""

    sql = "SELECT id, name, department, shift FROM nurses"
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY name"

    with get_connection() as connection:
        nurses = connection.execute(sql, parameters).fetchall()

    return render_template(
        "nurse_search.html",
        nurses=nurses,
        search_query=search_query,
        selected_shift=selected_shift
    )


@nurses_bp.route("/nurses/export.csv")
def nurse_export():
    import csv
    import io
    from flask import send_file

    with get_connection() as connection:
        nurses = connection.execute(
            "SELECT id, name, department, shift FROM nurses ORDER BY name"
        ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Name", "Department", "Shift"])

    for nurse in nurses:
        writer.writerow([
            nurse["id"],
            nurse["name"],
            nurse["department"],
            nurse["shift"]
        ])

    file_data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="nurses.csv"
    )


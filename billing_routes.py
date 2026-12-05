from flask import Blueprint, render_template, request, redirect, url_for, send_file
from datetime import datetime
from decimal import Decimal, InvalidOperation
import csv
import io
import os
import sqlite3

billing_bp = Blueprint("billing", __name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")
PAYMENT_METHODS = ("Cash", "Card", "Bank Transfer", "Insurance")


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def prepare_billing_tables():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number TEXT NOT NULL UNIQUE,
                patient_id INTEGER,
                patient_name TEXT NOT NULL,
                description TEXT NOT NULL,
                total_amount REAL NOT NULL CHECK (total_amount > 0),
                paid_amount REAL NOT NULL DEFAULT 0,
                due_date TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE SET NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS invoice_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                payment_method TEXT NOT NULL,
                paid_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE RESTRICT
            )
        """)


@billing_bp.before_request
def initialize_billing_tables():
    prepare_billing_tables()


def invoice_query():
    return """
        SELECT invoices.*,
               CASE
                   WHEN invoices.paid_amount >= invoices.total_amount THEN 'Paid'
                   WHEN invoices.paid_amount > 0 THEN 'Partially Paid'
                   WHEN invoices.due_date < date('now', 'localtime') THEN 'Overdue'
                   ELSE 'Unpaid'
               END AS status,
               invoices.total_amount - invoices.paid_amount AS balance
        FROM invoices
    """


@billing_bp.route("/billing")
def billing_dashboard():
    message_codes = {
        "invoice_created": "Invoice created successfully.",
        "payment_saved": "Payment recorded successfully.",
        "invalid_invoice": "Select a valid patient and complete all invoice fields.",
        "invalid_amount": "Enter a valid amount greater than zero.",
        "invalid_due_date": "Enter a valid due date.",
        "patient_missing": "The selected patient was not found.",
        "invoice_missing": "The selected invoice was not found.",
        "invalid_method": "Select a valid payment method.",
        "overpayment": "Payment cannot be greater than the remaining balance."
    }

    message_code = request.args.get("message", "")
    invoice_statuses = ("Unpaid", "Partially Paid", "Paid", "Overdue")
    selected_status = request.args.get("status", "").strip()
    if selected_status not in invoice_statuses:
        selected_status = ""
    with get_connection() as connection:
        patients = connection.execute(
            "SELECT id, name FROM patients ORDER BY name"
        ).fetchall()

        invoice_sql = "SELECT * FROM (" + invoice_query() + ") AS invoice_rows"
        invoice_parameters = ()
        if selected_status:
            invoice_sql += " WHERE status = ?"
            invoice_parameters = (selected_status,)
        invoice_sql += " ORDER BY created_at DESC, id DESC"
        invoices = connection.execute(invoice_sql, invoice_parameters).fetchall()

        open_invoices = connection.execute(
            invoice_query() + """
            WHERE invoices.paid_amount < invoices.total_amount
            ORDER BY invoices.created_at, invoices.id
            """
        ).fetchall()

        payments = connection.execute("""
            SELECT invoice_payments.id,
                   invoice_payments.amount,
                   invoice_payments.payment_method,
                   invoice_payments.paid_at,
                   invoices.invoice_number,
                   invoices.patient_name
            FROM invoice_payments
            JOIN invoices ON invoices.id = invoice_payments.invoice_id
            ORDER BY invoice_payments.id DESC
            LIMIT 20
        """).fetchall()

        totals = connection.execute("""
            SELECT COALESCE(SUM(total_amount), 0) AS invoiced,
                   COALESCE(SUM(total_amount - paid_amount), 0) AS outstanding
            FROM invoices
        """).fetchone()

    return render_template(
        "billing.html",
        patients=patients,
        invoices=invoices,
        open_invoices=open_invoices,
        payments=payments,
        payment_methods=PAYMENT_METHODS,
        invoiced=totals["invoiced"],
        outstanding=totals["outstanding"],
        message=message_codes.get(message_code),
        invoice_statuses=invoice_statuses,
        selected_status=selected_status
    )


@billing_bp.route("/billing/invoices", methods=["POST"])
def create_invoice():
    patient_id = request.form.get("patient_id", type=int)
    description = request.form.get("description", "").strip()
    amount_text = request.form.get("amount", "").strip()
    due_date = request.form.get("due_date", "").strip()

    if not patient_id or not description or not amount_text or not due_date:
        return redirect(url_for("billing.billing_dashboard", message="invalid_invoice"))

    try:
        amount = Decimal(amount_text).quantize(Decimal("0.01"))
        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        return redirect(url_for("billing.billing_dashboard", message="invalid_amount"))

    try:
        datetime.strptime(due_date, "%Y-%m-%d")
    except ValueError:
        return redirect(url_for("billing.billing_dashboard", message="invalid_due_date"))

    with get_connection() as connection:
        patient = connection.execute(
            "SELECT id, name FROM patients WHERE id = ?",
            (patient_id,)
        ).fetchone()

        if patient is None:
            return redirect(url_for("billing.billing_dashboard", message="patient_missing"))

        cursor = connection.execute("""
            INSERT INTO invoices (
                invoice_number, patient_id, patient_name, description,
                total_amount, paid_amount, due_date
            )
            VALUES ('PENDING', ?, ?, ?, ?, 0, ?)
        """, (
            patient["id"],
            patient["name"],
            description,
            float(amount),
            due_date
        ))

        invoice_id = cursor.lastrowid
        invoice_number = f"INV-{invoice_id:06d}"
        connection.execute(
            "UPDATE invoices SET invoice_number = ? WHERE id = ?",
            (invoice_number, invoice_id)
        )

    return redirect(url_for("billing.billing_dashboard", message="invoice_created"))


@billing_bp.route("/billing/payments", methods=["POST"])
def record_payment():
    invoice_id = request.form.get("invoice_id", type=int)
    amount_text = request.form.get("amount", "").strip()
    payment_method = request.form.get("payment_method", "").strip()

    if not invoice_id or payment_method not in PAYMENT_METHODS:
        return redirect(url_for("billing.billing_dashboard", message="invalid_method"))

    try:
        amount = Decimal(amount_text).quantize(Decimal("0.01"))
        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        return redirect(url_for("billing.billing_dashboard", message="invalid_amount"))

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        invoice = connection.execute(
            "SELECT id, total_amount, paid_amount FROM invoices WHERE id = ?",
            (invoice_id,)
        ).fetchone()

        if invoice is None:
            return redirect(url_for("billing.billing_dashboard", message="invoice_missing"))

        total = Decimal(f"{invoice['total_amount']:.2f}")
        paid = Decimal(f"{invoice['paid_amount']:.2f}")
        remaining = total - paid

        if amount > remaining:
            return redirect(url_for("billing.billing_dashboard", message="overpayment"))

        connection.execute("""
            INSERT INTO invoice_payments (invoice_id, amount, payment_method)
            VALUES (?, ?, ?)
        """, (invoice_id, float(amount), payment_method))

        connection.execute("""
            UPDATE invoices
            SET paid_amount = paid_amount + ?
            WHERE id = ?
        """, (float(amount), invoice_id))

    return redirect(url_for("billing.billing_dashboard", message="payment_saved"))


@billing_bp.route("/billing/export.csv")
def export_invoices():
    with get_connection() as connection:
        invoice_sql = "SELECT * FROM (" + invoice_query() + ") AS invoice_rows"
        invoice_parameters = ()
        if selected_status:
            invoice_sql += " WHERE status = ?"
            invoice_parameters = (selected_status,)
        invoice_sql += " ORDER BY created_at DESC, id DESC"
        invoices = connection.execute(invoice_sql, invoice_parameters).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Invoice Number", "Patient", "Description", "Total",
        "Paid", "Balance", "Due Date", "Status"
    ])

    for invoice in invoices:
        writer.writerow([
            invoice["invoice_number"],
            invoice["patient_name"],
            invoice["description"],
            invoice["total_amount"],
            invoice["paid_amount"],
            invoice["balance"],
            invoice["due_date"],
            invoice["status"]
        ])

    file_data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="hospital_invoices.csv"
    )


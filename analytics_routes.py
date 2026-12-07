import csv
import io
from flask import Blueprint, render_template, send_file
from hospital_analytics import HospitalAnalytics


analytics_bp = Blueprint("analytics", __name__)
analytics_service = HospitalAnalytics()


def collect_analytics():
    return {
        "overview": analytics_service.get_overview(),
        "appointment_breakdown": analytics_service.get_appointment_breakdown(),
        "monthly_collections": analytics_service.get_monthly_collections(),
        "doctor_activity": analytics_service.get_doctor_activity()
    }


@analytics_bp.route("/analytics")
def analytics_dashboard():
    return render_template("analytics.html", **collect_analytics())


@analytics_bp.route("/analytics/export.csv")
def export_analytics():
    report = collect_analytics()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Section", "Metric", "Value"])

    for metric, value in report["overview"].items():
        writer.writerow(["Overview", metric.replace("_", " ").title(), value])

    for row in report["appointment_breakdown"]:
        writer.writerow(["Appointments", row["status"], row["total"]])

    for row in report["monthly_collections"]:
        writer.writerow(["Monthly Collections", row["month"], row["collected"]])

    for row in report["doctor_activity"]:
        writer.writerow(["Doctor Activity", row["doctor_name"], row["appointment_count"]])

    file_data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="hospital_analytics.csv"
    )
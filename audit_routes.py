import csv
import io
from flask import Blueprint, render_template, request, send_file
from audit_trail_service import AuditTrailService


audit_bp = Blueprint("audit", __name__)
audit_service = AuditTrailService()


@audit_bp.before_request
def initialize_audit_log():
    audit_service.initialize()


def selected_filters():
    entity_type = request.args.get("entity", "").strip()
    action = request.args.get("action", "").strip()
    if entity_type not in audit_service.SOURCE_TABLES:
        entity_type = ""
    if action not in audit_service.ACTIONS:
        action = ""
    return entity_type, action


@audit_bp.route("/audit-log")
def audit_log():
    entity_type, action = selected_filters()
    return render_template(
        "audit_log.html",
        events=audit_service.list_events(entity_type or None, action or None),
        summary=audit_service.get_summary(),
        entities=audit_service.SOURCE_TABLES,
        actions=audit_service.ACTIONS,
        selected_entity=entity_type,
        selected_action=action
    )


@audit_bp.route("/audit-log/export.csv")
def export_audit_log():
    entity_type, action = selected_filters()
    events = audit_service.list_events(entity_type or None, action or None, 1000)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Event ID", "Entity", "Record ID", "Action", "Time"])
    for event in events:
        writer.writerow([
            event["id"],
            event["entity_type"],
            event["entity_id"],
            event["action"],
            event["occurred_at"]
        ])

    file_data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="hospital_audit_log.csv"
    )
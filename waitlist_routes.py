from flask import Blueprint, redirect, render_template, request, url_for
from waitlist_service import WaitlistService, WaitlistValidationError


waitlist_bp = Blueprint("waitlist", __name__)
waitlist_service = WaitlistService()


@waitlist_bp.before_request
def initialize_waitlist():
    waitlist_service.initialize()


@waitlist_bp.route("/waitlist", methods=["GET", "POST"])
def waitlist_dashboard():
    messages = {
        "saved": "Waiting list entry added.",
        "updated": "Waiting list status updated.",
        "deleted": "Waiting list entry deleted.",
        "missing": "The waiting list entry was not found."
    }
    error = None

    if request.method == "POST":
        try:
            waitlist_service.add_entry(
                request.form.get("patient_id"),
                request.form.get("doctor_id"),
                request.form.get("preferred_date", "").strip(),
                request.form.get("priority", ""),
                request.form.get("notes", "")
            )
            return redirect(url_for("waitlist.waitlist_dashboard", message="saved"))
        except WaitlistValidationError as exc:
            error = str(exc)

    selected_status = request.args.get("status", "").strip()
    if selected_status not in waitlist_service.STATUSES:
        selected_status = ""

    patients, doctors = waitlist_service.get_form_options()
    entries = waitlist_service.list_entries(selected_status or None)

    return render_template(
        "waitlist.html",
        patients=patients,
        doctors=doctors,
        entries=entries,
        statuses=waitlist_service.STATUSES,
        priorities=waitlist_service.PRIORITIES,
        selected_status=selected_status,
        error=error,
        success=messages.get(request.args.get("message", ""))
    )


@waitlist_bp.route("/waitlist/<int:entry_id>/status", methods=["POST"])
def update_waitlist_status(entry_id):
    try:
        updated = waitlist_service.update_status(
            entry_id, request.form.get("status", "")
        )
    except WaitlistValidationError:
        return redirect(url_for("waitlist.waitlist_dashboard"))

    message = "updated" if updated else "missing"
    return redirect(url_for("waitlist.waitlist_dashboard", message=message))


@waitlist_bp.route("/waitlist/<int:entry_id>/delete", methods=["POST"])
def delete_waitlist_entry(entry_id):
    deleted = waitlist_service.delete_entry(entry_id)
    message = "deleted" if deleted else "missing"
    return redirect(url_for("waitlist.waitlist_dashboard", message=message))
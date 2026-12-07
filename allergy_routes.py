from flask import Blueprint, redirect, render_template, request, url_for
from allergy_service import AllergyService, AllergyValidationError


allergy_bp = Blueprint("allergies", __name__)
allergy_service = AllergyService()


@allergy_bp.before_request
def initialize_allergy_table():
    allergy_service.initialize()


@allergy_bp.route("/allergies", methods=["GET", "POST"])
def allergy_dashboard():
    messages = {
        "saved": "Allergy record added.",
        "updated": "Allergy record updated.",
        "deleted": "Allergy record deleted.",
        "missing": "The allergy record was not found."
    }
    error = None

    if request.method == "POST":
        try:
            allergy_service.add_allergy(
                request.form.get("patient_id"),
                request.form.get("allergen"),
                request.form.get("reaction"),
                request.form.get("severity"),
                request.form.get("notes")
            )
            return redirect(url_for("allergies.allergy_dashboard", message="saved"))
        except AllergyValidationError as exc:
            error = str(exc)

    patient_filter = request.args.get("patient_id", "").strip()
    try:
        selected_patient = int(patient_filter) if patient_filter else None
    except ValueError:
        selected_patient = None

    patients = allergy_service.get_patients()
    allergies = allergy_service.list_allergies(selected_patient)

    return render_template(
        "allergies.html",
        patients=patients,
        allergies=allergies,
        severities=allergy_service.SEVERITIES,
        selected_patient=selected_patient,
        error=error,
        success=messages.get(request.args.get("message", ""))
    )


@allergy_bp.route("/allergies/<int:allergy_id>/edit", methods=["POST"])
def edit_allergy(allergy_id):
    try:
        updated = allergy_service.update_allergy(
            allergy_id,
            request.form.get("patient_id"),
            request.form.get("allergen"),
            request.form.get("reaction"),
            request.form.get("severity"),
            request.form.get("notes")
        )
    except AllergyValidationError as exc:
        return render_template(
            "allergies.html",
            patients=allergy_service.get_patients(),
            allergies=allergy_service.list_allergies(),
            severities=allergy_service.SEVERITIES,
            selected_patient=None,
            error=str(exc),
            success=None
        )

    message = "updated" if updated else "missing"
    return redirect(url_for("allergies.allergy_dashboard", message=message))


@allergy_bp.route("/allergies/<int:allergy_id>/delete", methods=["POST"])
def delete_allergy(allergy_id):
    deleted = allergy_service.delete_allergy(allergy_id)
    message = "deleted" if deleted else "missing"
    return redirect(url_for("allergies.allergy_dashboard", message=message))
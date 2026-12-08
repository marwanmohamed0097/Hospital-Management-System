from flask import Blueprint, redirect, render_template, request, url_for
from medicine_inventory_service import MedicineInventoryService


medicines_bp = Blueprint("medicines", __name__)
inventory = MedicineInventoryService()


@medicines_bp.before_request
def prepare_medicine_table():
    inventory.initialize()


def render_medicine_list(error=None):
    return render_template(
        "medicines.html",
        medicines=inventory.list_medicines(),
        summary=inventory.get_summary(),
        error=error
    )


@medicines_bp.route("/medicines", methods=["GET", "POST"])
def medicine_list():
    if request.method == "POST":
        try:
            medicine = inventory.normalize_form(request.form)
            inventory.create_medicine(medicine)
            return redirect(url_for("medicines.medicine_list", message="saved"))
        except ValueError as exc:
            return render_medicine_list(str(exc))

    message = "Medicine saved successfully." if request.args.get("message") == "saved" else None
    return render_template(
        "medicines.html",
        medicines=inventory.list_medicines(),
        summary=inventory.get_summary(),
        error=None,
        success=message
    )


@medicines_bp.route("/medicines/alerts")
def medicine_alerts():
    return render_template(
        "medicine_alerts.html",
        alerts=inventory.get_alerts(),
        summary=inventory.get_summary()
    )


@medicines_bp.route("/medicines/<int:medicine_id>/edit", methods=["GET", "POST"])
def edit_medicine(medicine_id):
    medicine = inventory.get_medicine(medicine_id)
    if medicine is None:
        return render_template("404.html"), 404

    error = None
    if request.method == "POST":
        try:
            values = inventory.normalize_form(request.form)
            if not inventory.update_medicine(medicine_id, values):
                return render_template("404.html"), 404
            return redirect(url_for("medicines.medicine_list", message="saved"))
        except ValueError as exc:
            error = str(exc)
            medicine = dict(request.form)

    return render_template("edit_medicine.html", medicine=medicine, error=error)


@medicines_bp.route("/medicines/<int:medicine_id>/delete", methods=["POST"])
def delete_medicine(medicine_id):
    inventory.delete_medicine(medicine_id)
    return redirect(url_for("medicines.medicine_list"))
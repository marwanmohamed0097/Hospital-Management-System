from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3


class MedicineInventoryService:
    def __init__(self, database_path=None):
        self.database_path = Path(database_path) if database_path else Path(__file__).with_name("hospital.db")

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self):
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS medicines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    price REAL NOT NULL,
                    minimum_stock INTEGER NOT NULL DEFAULT 5,
                    expiry_date TEXT
                )
            """)
            columns = {
                row["name"] for row in connection.execute(
                    "PRAGMA table_info(medicines)"
                ).fetchall()
            }
            if "minimum_stock" not in columns:
                connection.execute(
                    "ALTER TABLE medicines ADD COLUMN minimum_stock INTEGER NOT NULL DEFAULT 5"
                )
            if "expiry_date" not in columns:
                connection.execute(
                    "ALTER TABLE medicines ADD COLUMN expiry_date TEXT"
                )

    @staticmethod
    def normalize_form(form):
        name = (form.get("name") or "").strip()
        if not name or len(name) > 120:
            raise ValueError("Medicine name must contain 1 to 120 characters.")

        try:
            quantity = int(form.get("quantity", ""))
            minimum_stock = int(form.get("minimum_stock", "5"))
        except (TypeError, ValueError):
            raise ValueError("Quantity and minimum stock must be whole numbers.")

        if quantity < 0 or minimum_stock < 0:
            raise ValueError("Quantity and minimum stock cannot be negative.")

        try:
            price = Decimal((form.get("price") or "").strip())
            if not price.is_finite() or price < 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            raise ValueError("Enter a valid price of zero or more.")

        expiry_date = (form.get("expiry_date") or "").strip() or None
        if expiry_date:
            try:
                datetime.strptime(expiry_date, "%Y-%m-%d")
            except ValueError:
                raise ValueError("Enter a valid expiry date.")

        return {
            "name": name,
            "quantity": quantity,
            "minimum_stock": minimum_stock,
            "price": float(price.quantize(Decimal("0.01"))),
            "expiry_date": expiry_date
        }

    @staticmethod
    def _add_status(medicine):
        item = dict(medicine)
        today = date.today()
        expiry = None

        if item["expiry_date"]:
            try:
                expiry = date.fromisoformat(item["expiry_date"])
            except ValueError:
                expiry = None

        if expiry and expiry < today:
            item["status"] = "Expired"
        elif expiry and expiry <= today + timedelta(days=30):
            item["status"] = "Expiring Soon"
        elif item["quantity"] == 0:
            item["status"] = "Out of Stock"
        elif item["quantity"] <= item["minimum_stock"]:
            item["status"] = "Low Stock"
        else:
            item["status"] = "In Stock"

        return item

    def list_medicines(self):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM medicines ORDER BY name"
            ).fetchall()
            return [self._add_status(row) for row in rows]

    def get_medicine(self, medicine_id):
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM medicines WHERE id = ?",
                (medicine_id,)
            ).fetchone()
            return self._add_status(row) if row else None

    def create_medicine(self, medicine):
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO medicines
                    (name, quantity, price, minimum_stock, expiry_date)
                VALUES (?, ?, ?, ?, ?)
            """, (
                medicine["name"],
                medicine["quantity"],
                medicine["price"],
                medicine["minimum_stock"],
                medicine["expiry_date"]
            ))

    def update_medicine(self, medicine_id, medicine):
        with self._connection() as connection:
            cursor = connection.execute("""
                UPDATE medicines
                SET name = ?, quantity = ?, price = ?,
                    minimum_stock = ?, expiry_date = ?
                WHERE id = ?
            """, (
                medicine["name"],
                medicine["quantity"],
                medicine["price"],
                medicine["minimum_stock"],
                medicine["expiry_date"],
                medicine_id
            ))
            return cursor.rowcount == 1

    def delete_medicine(self, medicine_id):
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM medicines WHERE id = ?",
                (medicine_id,)
            )
            return cursor.rowcount == 1

    def get_alerts(self):
        return [
            item for item in self.list_medicines()
            if item["status"] != "In Stock"
        ]

    def get_summary(self):
        medicines = self.list_medicines()
        return {
            "total": len(medicines),
            "out_of_stock": sum(item["status"] == "Out of Stock" for item in medicines),
            "low_stock": sum(item["status"] == "Low Stock" for item in medicines),
            "expired": sum(item["status"] == "Expired" for item in medicines),
            "expiring_soon": sum(item["status"] == "Expiring Soon" for item in medicines)
        }
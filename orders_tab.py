import os
import re
from datetime import datetime

from PyQt6.QtWidgets import QDialog, QTableWidgetItem, QMessageBox
from PyQt6.uic import loadUi


ORDER_COLUMNS = [
    "Mã đơn",
    "Mã NV",
    "Mã KH",
    "Họ tên",
    "SĐT",
    "Thời gian vào",
    "Thời gian ra",
    "Tổng chi phí",
    "Trạng thái",
]

ROOM_MAP = {
    "rb_room_1": "P01",
    "rb_room_2": "P02",
    "rb_room_3": "P03",
    "rb_room_4": "P04",
    "rb_room_5": "P05",
    "rb_room_6": "P06",
    "rb_room_7": "P07",
    "rb_room_8": "P08",
    "rb_room_9": "P09",
    "rb_room_10": "P10",
}

DRINK_MAP = {
    "Cà phê đen": "DU01",
    "Cà phê sữa": "DU02",
    "Trà đào": "DU04",
    "Trà vải": "DU05",
    "Trà sữa truyền thống": "DU06",
    "Matcha Latte": "DU07",
    "Sinh tố bơ": "DU08",
    "Nước ép cam": "DU09",
    "Trà Olong": "DU06",
    "Cacao nóng": "DU10",
}


def connect_order_tab(window) -> None:
    window.btn_find_order.clicked.connect(lambda: load_orders_to_table(window))
    window.btn_add_order.clicked.connect(lambda: show_add_order_dialog(window))
    if hasattr(window, "cb_filter_order"):
        window.cb_filter_order.currentIndexChanged.connect(lambda *_: load_orders_to_table(window))
    if hasattr(window, "txt_search_order"):
        window.txt_search_order.textChanged.connect(lambda *_: load_orders_to_table(window))
        window.txt_search_order.returnPressed.connect(lambda *_: load_orders_to_table(window))
    load_orders_to_table(window)


def load_orders_to_table(window) -> None:
    if not getattr(window, "db_connection", None):
        return

    cursor = window.db_connection.cursor()
    try:
        search_text = (getattr(window.txt_search_order, "text", lambda: "")() or "").strip()
        filter_value = window.cb_filter_order.currentText().strip() if hasattr(window, "cb_filter_order") and hasattr(window.cb_filter_order, "currentText") else "Tất cả"
        rows = search_orders(cursor, search_text, filter_value)
        table = getattr(window, "table_orders", None)
        if table is None:
            return

        table.setRowCount(len(rows))
        table.setColumnCount(len(ORDER_COLUMNS))
        table.setHorizontalHeaderLabels(ORDER_COLUMNS)

        for row_idx, row in enumerate(rows):
            for col_idx, value in enumerate(row):
                if isinstance(value, datetime):
                    display_value = value.strftime("%Y-%m-%d %H:%M:%S")
                elif value is None:
                    display_value = ""
                else:
                    display_value = str(value)
                table.setItem(row_idx, col_idx, QTableWidgetItem(display_value))
    except Exception as exc:
        QMessageBox.warning(window, "Order Load Error", f"Unable to load orders:\n{exc}")
    finally:
        cursor.close()


def search_orders(cursor, search_text: str, filter_value: str):
    query = """
        SELECT
            h.MADON,
            h.MANV,
            h.MAKH,
            kh.HOTEN,
            kh.DIENTHOAI,
            h.THOIGIANVAO,
            h.THOIGIANRA,
            h.TONGCHIPHI,
            h.TRANGTHAI_THANHTOAN
        FROM HOADON h
        LEFT JOIN KHACHHANG kh ON h.MAKH = kh.MAKH
    """
    conditions = []
    params = []

    if search_text:
        conditions.append("(h.MADON LIKE ? OR kh.HOTEN LIKE ?)")
        like_text = f"%{search_text}%"
        params.extend([like_text, like_text])

    if filter_value == "Chưa thanh toán":
        conditions.append("(TRIM(COALESCE(h.TRANGTHAI_THANHTOAN, '')) = N'Chưa thanh toán')")
    elif filter_value == "Đã thanh toán":
        conditions.append("(TRIM(COALESCE(h.TRANGTHAI_THANHTOAN, '')) = N'Đã thanh toán')")

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY h.THOIGIANVAO DESC"
    cursor.execute(query, params)
    return cursor.fetchall()


def show_add_order_dialog(window) -> None:
    dialog = QDialog(window)
    dialog_ui_path = os.path.join(os.path.dirname(__file__), "add_order_dialog.ui")
    loadUi(dialog_ui_path, dialog)

    if hasattr(dialog, "btn_cancel"):
        dialog.btn_cancel.clicked.connect(dialog.reject)
    if hasattr(dialog, "btn_save"):
        dialog.btn_save.clicked.connect(lambda: save_order_from_dialog(window, dialog))

    dialog.exec()


def save_order_from_dialog(window, dialog) -> None:
    if not getattr(window, "db_connection", None):
        QMessageBox.critical(dialog, "Database Error", "No database connection available.")
        return

    customer_name = getattr(dialog, "txt_customer_name", None)
    customer_phone = getattr(dialog, "txt_customer_phone", None)
    if customer_name is None or customer_phone is None:
        QMessageBox.critical(dialog, "UI Error", "The order form could not be read.")
        return

    name_text = customer_name.text().strip()
    phone_text = customer_phone.text().strip()
    if not name_text:
        QMessageBox.warning(dialog, "Missing Data", "Please enter the customer name.")
        return

    cursor = window.db_connection.cursor()
    try:
        payload = build_order_payload(cursor, dialog, name_text, phone_text)

        cursor.execute(
            "INSERT INTO HOADON (MADON, THOIGIANVAO, THOIGIANRA, TRANGTHAI_THANHTOAN, TONGCHIPHI, MAKH, MANV) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                payload["order_id"],
                payload["created_at"],
                payload["checked_out_at"],
                payload["payment_status"],
                payload["total_cost"],
                payload["customer_id"],
                payload["employee_id"],
            ),
        )

        if payload["room_code"]:
            cursor.execute("INSERT INTO CHITIETDATPHONG (MADON, MAPHONG) VALUES (?, ?)", (payload["order_id"], payload["room_code"]))

        for drink_id, price, quantity in payload["drink_items"]:
            cursor.execute(
                "INSERT INTO CHITIETDONDAT (MADOUONG, MADON, SOLUONG, DONGIA) VALUES (?, ?, ?, ?)",
                (drink_id, payload["order_id"], quantity, price),
            )

        window.db_connection.commit()
        QMessageBox.information(dialog, "Saved", "The order was saved successfully.")
        dialog.accept()
        load_orders_to_table(window)
    except Exception as exc:
        window.db_connection.rollback()
        QMessageBox.critical(dialog, "Save Error", f"Unable to save the order:\n{exc}")
    finally:
        cursor.close()


def build_order_payload(cursor, dialog, name: str, phone: str) -> dict:
    customer_id = ensure_customer(cursor, name, phone)
    employee_id = find_default_employee(cursor)
    order_id = generate_order_id(cursor)
    room_code = get_selected_room_code(dialog)
    drink_items = get_selected_drinks(cursor, dialog)

    total_cost = 0.0
    if room_code:
        room_price = get_room_price(cursor, room_code)
        total_cost += room_price
    for _, price, quantity in drink_items:
        total_cost += price * quantity

    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "employee_id": employee_id,
        "room_code": room_code,
        "drink_items": drink_items,
        "total_cost": round(total_cost, 2),
        "created_at": datetime.now(),
        "checked_out_at": None,
        "payment_status": "Chưa thanh toán",
    }


def ensure_customer(cursor, name: str, phone: str) -> str:
    if phone:
        cursor.execute("SELECT TOP 1 MAKH FROM KHACHHANG WHERE DIENTHOAI = ?", (phone,))
        row = cursor.fetchone()
        if row:
            return row[0]

    cursor.execute("SELECT TOP 1 MAKH FROM KHACHHANG WHERE HOTEN = ?", (name,))
    row = cursor.fetchone()
    if row:
        return row[0]

    customer_id = generate_customer_id(cursor)
    cursor.execute("INSERT INTO KHACHHANG (MAKH, HOTEN, DIENTHOAI) VALUES (?, ?, ?)", (customer_id, name, phone or None))
    return customer_id


def find_default_employee(cursor) -> str:
    cursor.execute("SELECT TOP 1 MANV FROM NVPHUCVU")
    row = cursor.fetchone()
    return row[0] if row else "NV11"


def generate_order_id(cursor) -> str:
    cursor.execute("SELECT MADON FROM HOADON")
    existing = []
    for row in cursor.fetchall():
        if row and row[0]:
            match = re.match(r"HD(\d+)", str(row[0]).upper())
            if match:
                existing.append(int(match.group(1)))
    next_number = max(existing) + 1 if existing else 1
    return f"HD{next_number:03d}"


def generate_customer_id(cursor) -> str:
    cursor.execute("SELECT MAKH FROM KHACHHANG")
    existing = []
    for row in cursor.fetchall():
        if row and row[0]:
            match = re.match(r"KH(\d+)", str(row[0]).upper())
            if match:
                existing.append(int(match.group(1)))
    next_number = max(existing) + 1 if existing else 1
    return f"KH{next_number:03d}"


def get_selected_room_code(dialog) -> str:
    for widget_name, room_code in ROOM_MAP.items():
        widget = getattr(dialog, widget_name, None)
        if widget is not None and widget.isChecked():
            return room_code
    return ""


def get_selected_drinks(cursor, dialog):
    selected = []
    for index in range(1, 12):
        checkbox = getattr(dialog, f"chk_drink_{index}", None)
        if checkbox is None or not checkbox.isChecked():
            continue
        drink_label = checkbox.text().strip()
        drink_id = DRINK_MAP.get(drink_label)
        if not drink_id:
            continue
        cursor.execute("SELECT GIA FROM DOUONG WHERE MADOUONG = ?", (drink_id,))
        price_row = cursor.fetchone()
        price = price_row[0] if price_row and price_row[0] is not None else 0.0
        selected.append((drink_id, float(price), 1))
    return selected


def get_room_price(cursor, room_code: str) -> float:
    if not room_code:
        return 0.0
    cursor.execute("SELECT GIA FROM PHONG WHERE MAPHONG = ?", (room_code,))
    row = cursor.fetchone()
    return float(row[0]) if row and row[0] is not None else 0.0

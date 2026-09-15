import os
import re
from datetime import datetime

from PyQt6.QtCore import QDateTime, Qt
from PyQt6.QtWidgets import QAbstractItemView, QDateTimeEdit, QDialog, QDialogButtonBox, QLabel, QTableWidgetItem, QMessageBox, QVBoxLayout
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
    "rb_room_11": "P11",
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
    if hasattr(window, "btn_delete_order"):
        window.btn_delete_order.clicked.connect(lambda: delete_order_from_search(window))
    if hasattr(window, "cb_filter_order"):
        window.cb_filter_order.currentIndexChanged.connect(lambda *_: load_orders_to_table(window))
    if hasattr(window, "txt_search_order"):
        window.txt_search_order.textChanged.connect(lambda *_: load_orders_to_table(window))
        window.txt_search_order.returnPressed.connect(lambda *_: load_orders_to_table(window))

    table = getattr(window, "table_orders", None)
    if table is not None and not getattr(window, "_order_table_handler_connected", False):
        table.itemChanged.connect(lambda item: handle_order_status_change(window, item))
        table.cellDoubleClicked.connect(lambda row, col: handle_order_table_double_click(window, row, col))
        table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.SelectedClicked)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        window._order_table_handler_connected = True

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

        window._loading_orders_table = True
        try:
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

                    item = QTableWidgetItem(display_value)
                    if col_idx == len(ORDER_COLUMNS) - 1:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                        item.setData(Qt.ItemDataRole.UserRole, display_value)
                    else:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    table.setItem(row_idx, col_idx, item)
        finally:
            window._loading_orders_table = False
    except Exception as exc:
        QMessageBox.warning(window, "Order Load Error", f"Unable to load orders:\n{exc}")
    finally:
        cursor.close()


def parse_datetime_value(value):
    if isinstance(value, datetime):
        return value
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", ""))
    except ValueError:
        return None


def normalize_order_status(value: str) -> str:
    normalized = (value or "").strip()
    if normalized in {"Chưa thanh toán", "Chưa thanh toán"}:
        return "Chưa thanh toán"
    if normalized in {"Đã thanh toán", "da thanh toan", "đã thanh toán"}:
        return "Đã thanh toán"
    return normalized


def update_order_status(connection, order_id: str, status: str) -> bool:
    if not getattr(connection, "cursor", None):
        return False

    cursor = connection.cursor()
    try:
        cursor.execute("UPDATE HOADON SET TRANGTHAI_THANHTOAN = ? WHERE MADON = ?", (status, order_id))
        connection.commit()
        return True
    except Exception:
        connection.rollback()
        return False
    finally:
        cursor.close()


def clear_order_total_cost(cursor, order_id: str) -> None:
    cursor.execute("UPDATE HOADON SET TONGCHIPHI = ? WHERE MADON = ?", (0.0, order_id))


def calculate_order_total(cursor, order_id: str) -> float:
    total = 0.0

    cursor.execute("SELECT THOIGIANVAO, THOIGIANRA FROM HOADON WHERE MADON = ?", (order_id,))
    order_time_row = cursor.fetchone()
    check_in_dt = parse_datetime_value(order_time_row[0]) if order_time_row else None
    check_out_dt = parse_datetime_value(order_time_row[1]) if order_time_row and len(order_time_row) > 1 else None

    if check_in_dt and check_out_dt and check_out_dt > check_in_dt:
        cursor.execute("SELECT TOP 1 MAPHONG FROM CHITIETDATPHONG WHERE MADON = ?", (order_id,))
        room_row = cursor.fetchone()
        if room_row and room_row[0]:
            cursor.execute("SELECT GIA FROM PHONG WHERE MAPHONG = ?", (room_row[0],))
            room_price_row = cursor.fetchone()
            if room_price_row and room_price_row[0] is not None:
                hours_used = (check_out_dt - check_in_dt).total_seconds() / 3600
                total += float(room_price_row[0]) * hours_used

    if not check_out_dt:
        return 0.0

    cursor.execute("SELECT DONGIA, SOLUONG FROM CHITIETDONDAT WHERE MADON = ?", (order_id,))
    for price, quantity in cursor.fetchall():
        if price is None:
            continue
        qty = int(quantity or 1)
        total += float(price) * qty

    return round(total, 2)


def update_order_time(window, order_id: str, column_name: str, value) -> bool:
    if not getattr(window, "db_connection", None):
        return False

    cursor = window.db_connection.cursor()
    try:
        if column_name == "THOIGIANRA":
            if value is None:
                cursor.execute(
                    "UPDATE HOADON SET THOIGIANRA = ?, TONGCHIPHI = ? WHERE MADON = ?",
                    (None, 0.0, order_id),
                )
            else:
                total_cost = calculate_order_total(cursor, order_id)
                cursor.execute(
                    "UPDATE HOADON SET THOIGIANRA = ?, TONGCHIPHI = ? WHERE MADON = ?",
                    (value, total_cost, order_id),
                )
        else:
            cursor.execute(
                "UPDATE HOADON SET THOIGIANVAO = ? WHERE MADON = ?",
                (value, order_id),
            )
        window.db_connection.commit()
        return True
    except Exception:
        window.db_connection.rollback()
        return False
    finally:
        cursor.close()


def handle_order_table_double_click(window, row: int, col: int) -> None:
    table = getattr(window, "table_orders", None)
    if table is None:
        return

    if col not in {5, 6}:
        return

    order_id_item = table.item(row, 0)
    if order_id_item is None:
        return

    order_id = order_id_item.text().strip()
    if not order_id:
        return

    column_name = "THOIGIANVAO" if col == 5 else "THOIGIANRA"
    current_value = table.item(row, col).text().strip() if table.item(row, col) else ""
    current_dt = parse_datetime_value(current_value) or datetime.now()

    dialog = QDialog(window)
    dialog.setWindowTitle("Chỉnh sửa thời gian" if current_value else "Nhập thời gian")
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel("Chọn thời gian"))

    datetime_edit = QDateTimeEdit(dialog)
    datetime_edit.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
    datetime_edit.setDateTime(QDateTime(current_dt.year, current_dt.month, current_dt.day, current_dt.hour, current_dt.minute, current_dt.second))
    datetime_edit.setCalendarPopup(True)
    layout.addWidget(datetime_edit)

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    if dialog.exec() == QDialog.DialogCode.Accepted:
        selected_dt = datetime_edit.dateTime().toPyDateTime()
        if update_order_time(window, order_id, column_name, selected_dt):
            QMessageBox.information(window, "Updated", "Đã lưu thời gian thành công.")
            load_orders_to_table(window)
        else:
            QMessageBox.warning(window, "Update Failed", "Không thể lưu thời gian.")
    else:
        clear_choice = QMessageBox.question(window, "Xóa thời gian", "Bạn có muốn xóa thời gian này không?")
        if clear_choice == QMessageBox.StandardButton.Yes:
            if update_order_time(window, order_id, column_name, None):
                QMessageBox.information(window, "Cleared", "Đã xóa thời gian và đặt tổng tiền về 0.")
                load_orders_to_table(window)
            else:
                QMessageBox.warning(window, "Update Failed", "Không thể xóa thời gian.")


def handle_order_status_change(window, item) -> None:
    if getattr(window, "_loading_orders_table", False) or getattr(window, "_updating_order_status", False):
        return

    table = getattr(window, "table_orders", None)
    if table is None or item is None or item.column() != len(ORDER_COLUMNS) - 1:
        return

    order_id_item = table.item(item.row(), 0)
    if order_id_item is None:
        return

    order_id = order_id_item.text().strip()
    new_status = normalize_order_status(item.text())
    previous_status = item.data(Qt.ItemDataRole.UserRole) or ""
    if not order_id or not new_status:
        return

    window._updating_order_status = True
    try:
        if update_order_status(window.db_connection, order_id, new_status):
            item.setData(Qt.ItemDataRole.UserRole, new_status)
            QMessageBox.information(window, "Updated", "Trạng thái đơn hàng đã được cập nhật.")
            load_orders_to_table(window)
        else:
            item.setText(previous_status)
            QMessageBox.warning(window, "Update Failed", "Không thể cập nhật trạng thái đơn hàng.")
    finally:
        window._updating_order_status = False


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


def delete_order_from_search(window) -> None:
    if not getattr(window, "db_connection", None):
        QMessageBox.critical(window, "Database Error", "No database connection available.")
        return

    search_text = (getattr(window.txt_search_order, "text", lambda: "")() or "").strip()
    if not search_text:
        QMessageBox.warning(window, "Missing Data", "Vui lòng nhập mã đơn vào ô tìm kiếm trước khi xóa.")
        return

    confirm = QMessageBox.question(window, "Xác nhận", f"Bạn có chắc muốn xóa đơn {search_text} không?")
    if confirm != QMessageBox.StandardButton.Yes:
        return

    order_id = search_text.strip()
    cursor = window.db_connection.cursor()
    try:
        cursor.execute("SELECT TOP 1 MADON FROM HOADON WHERE MADON = ?", (order_id,))
        if cursor.fetchone() is None:
            QMessageBox.warning(window, "Not Found", "Không tìm thấy đơn hàng cần xóa.")
            return

        cursor.execute("DELETE FROM CHITIETDONDAT WHERE MADON = ?", (order_id,))
        cursor.execute("DELETE FROM CHITIETDATPHONG WHERE MADON = ?", (order_id,))
        clear_order_total_cost(cursor, order_id)
        cursor.execute("DELETE FROM HOADON WHERE MADON = ?", (order_id,))
        window.db_connection.commit()
        QMessageBox.information(window, "Deleted", "Đơn hàng đã được xóa khỏi cơ sở dữ liệu.")
        load_orders_to_table(window)
    except Exception as exc:
        window.db_connection.rollback()
        QMessageBox.critical(window, "Delete Error", f"Không thể xóa đơn hàng:\n{exc}")
    finally:
        cursor.close()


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

    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "employee_id": employee_id,
        "room_code": room_code,
        "drink_items": drink_items,
        "total_cost": 0.0,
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

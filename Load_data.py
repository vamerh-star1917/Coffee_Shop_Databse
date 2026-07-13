import re
from datetime import date, datetime, time
from typing import Optional, Sequence

from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem, QMessageBox


def normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def format_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date, time)):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value).strip()


def load_all_data(window) -> None:
    """Load data from SQL Server into the main UI tables and detail labels."""
    if not getattr(window, "db_connection", None):
        return

    cursor = window.db_connection.cursor()
    try:
        load_table_data(cursor, window, "table_orders", ["hoadon", "chitietdondat", "chitietdatphong", "orders"])
        load_table_data(cursor, window, "table_rooms", ["phong", "phongpublic", "phongprivate", "phonghop", "rooms"])
        load_table_data(cursor, window, "table_staff", ["nhanvien", "nvdonphong", "nvphucvu", "staff"])
        load_table_data(cursor, window, "table_cleaning", ["phieudon", "cleaning"])
        load_table_data(cursor, window, "table_inspection", ["phieukiemtra", "inspection"])
        load_table_data(cursor, window, "table_facilities", ["cosovatchat", "facilities"])
        load_table_data(cursor, window, "table_info", ["hopdong", "quanly", "chuquan", "chumatbang"])
        populate_info_labels(cursor, window)
        apply_tab_filters(window)
    except Exception as exc:
        QMessageBox.warning(window, "Data Load Error", f"Unable to load all data from SQL Server:\n{exc}")
    finally:
        cursor.close()


def apply_tab_filters(window) -> None:
    if not getattr(window, "db_connection", None):
        return

    cursor = window.db_connection.cursor()
    try:
        load_filtered_table(cursor, window, "table_rooms", "PHONG", ["LOAIPHONG", "TRANGTHAI"], "cb_filter_room", "txt_search_room")
        load_filtered_table(cursor, window, "table_staff", "NHANVIEN", ["HOTEN", "TRANGTHAI_LAMVIEC"], "cb_filter_staff", "txt_search_staff")
        load_filtered_table(cursor, window, "table_inspection", "PHIEUKIEMTRA", ["KETQUA"], "cb_filter_inspection", "txt_search_inspection")
        load_filtered_table(cursor, window, "table_facilities", "COSOVATCHAT", ["TRANGTHAI"], "cb_filter_facilities", "txt_search_facilities")
    except Exception as exc:
        QMessageBox.warning(window, "Filter Load Error", f"Unable to apply table filters:\n{exc}")
    finally:
        cursor.close()


def load_filtered_table(cursor, window, table_widget_name: str, table_name: str, text_columns: Sequence[str], combo_name: str, text_name: str) -> None:
    combo_widget = getattr(window, combo_name, None)
    text_widget = getattr(window, text_name, None)
    if combo_widget is None:
        return

    combo_value = combo_widget.currentText().strip()
    search_text = text_widget.text().strip() if text_widget is not None and hasattr(text_widget, "text") else ""

    query = f"SELECT * FROM [{table_name}]"
    conditions = []
    params = []

    if combo_value and combo_value != "Tất cả":
        if table_name == "PHONG" and combo_value in {"Public", "Private", "Meeting"}:
            conditions.append("LOAIPHONG = ?")
            params.append(combo_value)
        elif table_name == "NHANVIEN" and combo_value in {"Đang làm việc", "Đang nghỉ phép"}:
            conditions.append("TRANGTHAI_LAMVIEC = ?")
            params.append(combo_value)
        elif table_name == "PHIEUKIEMTRA" and combo_value in {"Đạt", "Hỏng"}:
            conditions.append("KETQUA = ?")
            params.append(combo_value)
        elif table_name == "COSOVATCHAT" and combo_value in {"Tốt", "Hỏng"}:
            conditions.append("TINHTRANG = ?")
            params.append(combo_value)

    if search_text:
        text_clauses = []
        for column in text_columns:
            text_clauses.append(f"{column} LIKE ?")
            params.append(f"%{search_text}%")
        if text_clauses:
            conditions.append("(" + " OR ".join(text_clauses) + ")")

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    columns = [column[0] for column in (cursor.description or [])]

    table_widget = getattr(window, table_widget_name, None)
    if not isinstance(table_widget, QTableWidget):
        return

    table_widget.setRowCount(len(rows))
    table_widget.setColumnCount(len(columns))
    table_widget.setHorizontalHeaderLabels(columns)

    for row_idx, row in enumerate(rows):
        for col_idx, value in enumerate(row):
            table_widget.setItem(row_idx, col_idx, QTableWidgetItem(format_value(value)))


def load_table_data(cursor, window, table_widget_name: str, candidates: Sequence[str]) -> None:
    table_name = find_table_name(cursor, candidates)
    if not table_name:
        return

    cursor.execute(f"SELECT * FROM [{table_name}]")
    rows = cursor.fetchall()
    columns = [column[0] for column in (cursor.description or [])]

    table_widget = getattr(window, table_widget_name, None)
    if not isinstance(table_widget, QTableWidget):
        return

    table_widget.setRowCount(len(rows))
    table_widget.setColumnCount(len(columns))
    table_widget.setHorizontalHeaderLabels(columns)

    for row_idx, row in enumerate(rows):
        for col_idx, value in enumerate(row):
            table_widget.setItem(row_idx, col_idx, QTableWidgetItem(format_value(value)))


def populate_info_labels(cursor, window) -> None:
    contract_table = find_table_name(cursor, ["hopdong", "contract", "info", "thongtin"])
    owner_table = find_table_name(cursor, ["chumatbang", "owner", "landlord"])
    manager_table = find_table_name(cursor, ["chuquan", "manager", "ownercompany"])
    if not contract_table:
        return

    cursor.execute(
        f"""
        SELECT TOP 1
            h.MAHOPDONG,
            h.NGAYKY,
            h.NGAYHETHAN,
            h.SOTIENTHUE,
            h.TRANGTHAI,
            h.MACQ,
            h.MAMB,
            c.TEN
        FROM [{contract_table}] h
        LEFT JOIN [{manager_table}] c ON h.MACQ = c.MACQ
        """
        if manager_table else
        f"SELECT TOP 1 MAHOPDONG, NGAYKY, NGAYHETHAN, SOTIENTHUE, TRANGTHAI, MACQ, MAMB, NULL AS TEN FROM [{contract_table}]"
    )
    contract_row = cursor.fetchone()
    if not contract_row:
        return

    owner_row = None
    if owner_table:
        cursor.execute(f"SELECT TOP 1 TENCMB, DIENTHOAI, DIACHI, THONGTINTHUE FROM [{owner_table}]")
        owner_row = cursor.fetchone()

    manager_row = None
    if manager_table:
        cursor.execute(f"SELECT TOP 1 MACQ, TEN FROM [{manager_table}]")
        manager_row = cursor.fetchone()

    labels = [
        (window.data_hd_ma, f"Mã hợp đồng: {format_value(contract_row[0])}"),
        (window.data_hd_ngayky, f"Ngày ký: {format_value(contract_row[1])}"),
        (window.data_hd_ngayhethan, f"Ngày hết hạn: {format_value(contract_row[2])}"),
        (window.data_hd_tien, f"Số tiền thuê: {format_value(contract_row[3])}"),
        (window.data_hd_trangthai, f"Trạng thái: {format_value(contract_row[4])}"),
        (window.data_hd_macq, f"Mã CQ: {format_value(contract_row[5])}"),
        (window.data_hd_mamb, f"Mã MB: {format_value(contract_row[6])}"),
        (window.data_hd_ten, f"Tên: {format_value(contract_row[7])}"),
        (window.data_mb_ten, f"Họ tên: {format_value(owner_row[0] if owner_row else '')}"),
        (window.data_mb_sdt, f"SĐT: {format_value(owner_row[1] if owner_row else '')}"),
        (window.data_mb_diachi, f"Địa chỉ: {format_value(owner_row[2] if owner_row else '')}"),
        (window.data_mb_thongtinthue, f"Thông tin thuê: {format_value(owner_row[3] if owner_row else '')}"),
        (window.data_cq_ma, f"Mã CQ: {format_value(manager_row[0] if manager_row else '')}"),
        (window.data_cq_ten, f"Tên chủ quán: {format_value(manager_row[1] if manager_row else '')}"),
    ]

    for label, text in labels:
        label.setText(text)


def find_table_name(cursor, candidates: Sequence[str]) -> Optional[str]:
    cursor.execute(
        """
        SELECT TABLE_SCHEMA, TABLE_NAME
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
        """
    )
    tables = cursor.fetchall()
    if not tables:
        return None

    normalized = {normalize_name(table_name): table_name for _, table_name in tables}

    for candidate in candidates:
        key = normalize_name(candidate)
        if key in normalized:
            return normalized[key]

    for candidate in candidates:
        key = normalize_name(candidate)
        for table_name in normalized.keys():
            if key in table_name or table_name in key:
                return normalized[table_name]

    return None

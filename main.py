import os
import sys
import pyodbc
from abc import ABC, abstractmethod
from PyQt6.QtWidgets import QApplication, QMainWindow, QDialog, QHeaderView, QMessageBox
from PyQt6.uic import loadUi

from Load_data import load_all_data
from orders_tab import connect_order_tab

class ConnectBase(ABC):
    @abstractmethod
    def connect(self):
        raise NotImplementedError

    @abstractmethod
    def disconnect(self):
        raise NotImplementedError

    @abstractmethod
    def execute_query(self, query, params=None):
        raise NotImplementedError

class connect(ConnectBase):
    def __init__(self, server, database, username, password):
        self.server = server
        self.database = database
        self.username = username
        self.password = password
        self.connection = None

    def connect(self):
        conn_str = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={self.server};"
            f"DATABASE={self.database};"
            f"UID={self.username};"
            f"PWD={self.password};"
        )
        self.connection = pyodbc.connect(conn_str)
        self.connection.autocommit = False
        return self.connection

    def disconnect(self):
        if self.connection:
            self.connection.close()
            self.connection = None

    def execute_query(self, query, params=None):
        if self.connection is None:
            raise RuntimeError("Database connection is not open.")
        cursor = self.connection.cursor()
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        return cursor

class StudyBoxApp(QMainWindow):
    def __init__(self):
        super().__init__()
        # 1. Tải giao diện chính
        ui_path = os.path.join(os.path.dirname(__file__), "mainwindow.ui")
        loadUi(ui_path, self)

        self.db_connection = None
        self.connect_to_sql_server()

        if hasattr(self, "stackedWidget"):
            self.stackedWidget.setCurrentIndex(0)
        
        # 2. Xử lý logic chuyển trang cho Sidebar
        self.btn_nav_orders.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(0))
        self.btn_nav_rooms.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(1))
        self.btn_nav_staff.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(2))
        self.btn_nav_cleaning.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(3))
        self.btn_nav_inspection.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(4))
        self.btn_nav_facilities.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(5))
        self.btn_nav_info.clicked.connect(lambda: self.stackedWidget.setCurrentIndex(6))

        # 3. Kéo giãn đều các cột trong TOÀN BỘ TableWidget (Giải quyết mảng trắng)
        self.stretch_table_columns()

        # 4. Tải dữ liệu từ SQL Server vào giao diện
        if self.db_connection:
            load_all_data(self)
            connect_order_tab(self)
            self.connect_filter_handlers()

        # 5. Xử lý sự kiện bấm nút "+ Thêm đơn" hiện Pop-up
        if not hasattr(self, 'btn_add_order'):
            self.btn_add_order.clicked.connect(self.show_add_order_popup)
    
    def stretch_table_columns(self):
        # Danh sách các bảng có trong giao diện
        tables = [
            self.table_orders, 
            self.table_rooms, 
            self.table_staff,
            self.table_cleaning, 
            self.table_inspection, 
            self.table_facilities, 
            self.table_info
        ]
        # Lặp qua từng bảng và set thuộc tính Stretch (Kéo giãn)
        for table in tables:
            header = table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    def connect_filter_handlers(self):
        for combo_name, text_name in [
            ("cb_filter_room", "txt_search_room"),
            ("cb_filter_staff", "txt_search_staff"),
            ("cb_filter_inspection", "txt_search_inspection"),
            ("cb_filter_facilities", "txt_search_facilities"),
        ]:
            combo = getattr(self, combo_name, None)
            text_edit = getattr(self, text_name, None)
            if combo is not None:
                combo.currentIndexChanged.connect(lambda *_: self.refresh_filter_tables())
            if text_edit is not None:
                text_edit.textChanged.connect(lambda *_: self.refresh_filter_tables())
                text_edit.returnPressed.connect(lambda *_: self.refresh_filter_tables())

        self.btn_find_order.clicked.connect(lambda *_: self.refresh_order_table())
        if hasattr(self, "txt_search_order"):
            self.txt_search_order.returnPressed.connect(lambda *_: self.refresh_order_table())

    def refresh_filter_tables(self):
        if not self.db_connection:
            return
        from Load_data import apply_tab_filters
        apply_tab_filters(self)

    def refresh_order_table(self):
        if not self.db_connection:
            return
        from orders_tab import load_orders_to_table
        load_orders_to_table(self)

    def show_add_order_popup(self):
        # Tạo và hiển thị Dialog từ file add_order_dialog.ui
        dialog = QDialog(self)
        dialog_ui_path = os.path.join(os.path.dirname(__file__), "add_order_dialog.ui")
        loadUi(dialog_ui_path, dialog)
        
        # (Tùy chọn) Bắt sự kiện nút Hủy trong Dialog để đóng cửa sổ
        # Nếu trong file UI nút Hủy tên là btn_cancel
        if hasattr(dialog, 'btn_cancel'):
            dialog.btn_cancel.clicked.connect(dialog.reject)
            
        dialog.exec()
        
    # Kết nối đến SQL Server
    def connect_to_sql_server(self):
        try:
            self.db_connector = connect(
                server="TRONG-VAMERH",
                database="COFFEE",
                username="User1",
                password="1234567"
            )
            self.db_connection = self.db_connector.connect()
            print("Connected to SQL Server")
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Cannot connect to SQL Server:\n{e}")
            self.db_connection = None
            self.db_connector = None

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StudyBoxApp()
    window.show()
    sys.exit(app.exec())
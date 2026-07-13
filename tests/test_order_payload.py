import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'orders_tab.py'
spec = importlib.util.spec_from_file_location('orders_tab', path)
orders_tab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(orders_tab)


def test_generate_order_id_sequence():
    class FakeCursor:
        def __init__(self):
            self.rows = [('HD001',), ('HD003',)]
        def execute(self, query, params=None):
            self.query = query
        def fetchall(self):
            return self.rows

    cursor = FakeCursor()
    assert orders_tab.generate_order_id(cursor) == 'HD004'


def test_generate_customer_id_sequence():
    class FakeCursor:
        def __init__(self):
            self.rows = [('KH001',), ('KH003',)]
        def execute(self, query, params=None):
            self.query = query
        def fetchall(self):
            return self.rows

    cursor = FakeCursor()
    assert orders_tab.generate_customer_id(cursor) == 'KH004'

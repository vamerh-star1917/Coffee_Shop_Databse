import pyodbc
conn = pyodbc.connect('DRIVER={ODBC Driver 17 for SQL Server};SERVER=TRONG-VAMERH;DATABASE=COFFEE;UID=User1;PWD=1234567')
cur = conn.cursor()
cur.execute("SELECT COLUMN_NAME, IS_NULLABLE, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='HOADON' AND COLUMN_NAME='TONGCHIPHI'")
print(cur.fetchone())
conn.close()

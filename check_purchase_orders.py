from sqlalchemy import text

from backend.database.database import engine


with engine.connect() as connection:
    result = connection.execute(
        text("""
            SELECT TOP 20
                PurchaseOrderID,
                OrderNumber,
                Status
            FROM PurchaseOrders
            ORDER BY PurchaseOrderID DESC
        """)
    )

    print("\n=== PURCHASE ORDERS ===\n")

    for row in result:
        print(row)
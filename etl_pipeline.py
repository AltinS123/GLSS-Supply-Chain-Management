"""GLSS PostgreSQL ETL: master data, purchase orders, goods receipts, and stock movements.

Run: python etl_pipeline.py
Requires db.py with get_engine() and existing RAW/STAGING/DW tables.
"""

from decimal import Decimal
from sqlalchemy import text
from db import get_engine


STAGING_MATERIALS = """
INSERT INTO staging.stg_materials
    (material_id, material_description, category, unit_of_measure, standard_price)
SELECT UPPER(TRIM(material_id)), TRIM(material_description), TRIM(category),
       UPPER(TRIM(unit_of_measure)), standard_price
FROM raw.materials
WHERE TRUE
ON CONFLICT (material_id) DO UPDATE SET
    material_description = EXCLUDED.material_description,
    category = EXCLUDED.category,
    unit_of_measure = EXCLUDED.unit_of_measure,
    standard_price = EXCLUDED.standard_price
"""

STAGING_SUPPLIERS = """
INSERT INTO staging.stg_suppliers
    (supplier_id, supplier_name, country, supplier_category)
SELECT UPPER(TRIM(supplier_id)), TRIM(supplier_name), TRIM(country),
       TRIM(supplier_category)
FROM raw.suppliers
WHERE TRUE
ON CONFLICT (supplier_id) DO UPDATE SET
    supplier_name = EXCLUDED.supplier_name,
    country = EXCLUDED.country,
    supplier_category = EXCLUDED.supplier_category
"""

STAGING_WAREHOUSES = """
INSERT INTO staging.stg_warehouses
    (warehouse_id, warehouse_name, region, warehouse_type)
SELECT UPPER(TRIM(warehouse_id)), TRIM(warehouse_name), TRIM(region),
       TRIM(warehouse_type)
FROM raw.warehouses
WHERE TRUE
ON CONFLICT (warehouse_id) DO UPDATE SET
    warehouse_name = EXCLUDED.warehouse_name,
    region = EXCLUDED.region,
    warehouse_type = EXCLUDED.warehouse_type
"""

DIM_MATERIAL = """
INSERT INTO dw.dim_material
    (material_id, material_description, category, unit_of_measure, standard_price)
SELECT material_id, material_description, category, unit_of_measure, standard_price
FROM staging.stg_materials
WHERE TRUE
ON CONFLICT (material_id) DO UPDATE SET
    material_description = EXCLUDED.material_description,
    category = EXCLUDED.category,
    unit_of_measure = EXCLUDED.unit_of_measure,
    standard_price = EXCLUDED.standard_price
"""

DIM_SUPPLIER = """
INSERT INTO dw.dim_supplier
    (supplier_id, supplier_name, country, supplier_category)
SELECT supplier_id, supplier_name, country, supplier_category
FROM staging.stg_suppliers
WHERE TRUE
ON CONFLICT (supplier_id) DO UPDATE SET
    supplier_name = EXCLUDED.supplier_name,
    country = EXCLUDED.country,
    supplier_category = EXCLUDED.supplier_category
"""

DIM_WAREHOUSE = """
INSERT INTO dw.dim_warehouse
    (warehouse_id, warehouse_name, region, warehouse_type)
SELECT warehouse_id, warehouse_name, region, warehouse_type
FROM staging.stg_warehouses
WHERE TRUE
ON CONFLICT (warehouse_id) DO UPDATE SET
    warehouse_name = EXCLUDED.warehouse_name,
    region = EXCLUDED.region,
    warehouse_type = EXCLUDED.warehouse_type
"""

STAGING_PURCHASE_ORDERS = """
INSERT INTO staging.stg_purchase_orders
    (po_number, item_number, supplier_id, order_date,
     expected_delivery_date, po_status, currency, material_id,
     warehouse_id, quantity, unit_price, po_line_value)
SELECT UPPER(TRIM(h.po_number)), i.item_number,
       UPPER(TRIM(h.supplier_id)), h.order_date,
       h.expected_delivery_date, TRIM(h.po_status),
       UPPER(TRIM(h.currency)), UPPER(TRIM(i.material_id)),
       UPPER(TRIM(i.warehouse_id)), i.quantity, i.unit_price,
       ROUND(i.quantity * i.unit_price, 2)
FROM raw.purchase_order_headers AS h
JOIN raw.purchase_order_items AS i ON i.po_number = h.po_number
WHERE TRUE
ON CONFLICT (po_number, item_number) DO UPDATE SET
    supplier_id = EXCLUDED.supplier_id,
    order_date = EXCLUDED.order_date,
    expected_delivery_date = EXCLUDED.expected_delivery_date,
    po_status = EXCLUDED.po_status,
    currency = EXCLUDED.currency,
    material_id = EXCLUDED.material_id,
    warehouse_id = EXCLUDED.warehouse_id,
    quantity = EXCLUDED.quantity,
    unit_price = EXCLUDED.unit_price,
    po_line_value = EXCLUDED.po_line_value
"""

DW_PURCHASE_ORDERS = """
INSERT INTO dw.fact_purchase_orders
    (po_number, item_number, supplier_key, material_key, warehouse_key,
     order_date_key, expected_delivery_date_key, po_status, currency,
     ordered_quantity, unit_price, po_line_value)
SELECT p.po_number, p.item_number, s.supplier_key, m.material_key,
       w.warehouse_key, od.date_key, ed.date_key, p.po_status,
       p.currency, p.quantity, p.unit_price, p.po_line_value
FROM staging.stg_purchase_orders AS p
LEFT JOIN dw.dim_supplier AS s ON s.supplier_id = p.supplier_id
LEFT JOIN dw.dim_material AS m ON m.material_id = p.material_id
LEFT JOIN dw.dim_warehouse AS w ON w.warehouse_id = p.warehouse_id
LEFT JOIN dw.dim_date AS od ON od.full_date = p.order_date
LEFT JOIN dw.dim_date AS ed ON ed.full_date = p.expected_delivery_date
WHERE TRUE
ON CONFLICT (po_number, item_number) DO UPDATE SET
    supplier_key = EXCLUDED.supplier_key,
    material_key = EXCLUDED.material_key,
    warehouse_key = EXCLUDED.warehouse_key,
    order_date_key = EXCLUDED.order_date_key,
    expected_delivery_date_key = EXCLUDED.expected_delivery_date_key,
    po_status = EXCLUDED.po_status,
    currency = EXCLUDED.currency,
    ordered_quantity = EXCLUDED.ordered_quantity,
    unit_price = EXCLUDED.unit_price,
    po_line_value = EXCLUDED.po_line_value
"""


STAGING_GOODS_RECEIPTS = """
INSERT INTO staging.stg_goods_receipts
    (gr_id, po_number, item_number, receipt_date, supplier_id,
     material_id, warehouse_id, currency, received_quantity,
     unit_price, received_value)
SELECT UPPER(TRIM(gr.gr_id)), UPPER(TRIM(gr.po_number)),
       gr.item_number, gr.receipt_date,
       UPPER(TRIM(h.supplier_id)), UPPER(TRIM(i.material_id)),
       UPPER(TRIM(i.warehouse_id)), UPPER(TRIM(h.currency)),
       gr.received_quantity, i.unit_price,
       ROUND(gr.received_quantity * i.unit_price, 2)
FROM raw.goods_receipts AS gr
LEFT JOIN raw.purchase_order_headers AS h
    ON UPPER(TRIM(h.po_number)) = UPPER(TRIM(gr.po_number))
LEFT JOIN raw.purchase_order_items AS i
    ON UPPER(TRIM(i.po_number)) = UPPER(TRIM(gr.po_number))
   AND i.item_number = gr.item_number
WHERE TRUE
ON CONFLICT (gr_id) DO UPDATE SET
    po_number = EXCLUDED.po_number,
    item_number = EXCLUDED.item_number,
    receipt_date = EXCLUDED.receipt_date,
    supplier_id = EXCLUDED.supplier_id,
    material_id = EXCLUDED.material_id,
    warehouse_id = EXCLUDED.warehouse_id,
    currency = EXCLUDED.currency,
    received_quantity = EXCLUDED.received_quantity,
    unit_price = EXCLUDED.unit_price,
    received_value = EXCLUDED.received_value
"""

DW_GOODS_RECEIPTS = """
INSERT INTO dw.fact_goods_receipts
    (gr_id, po_number, item_number, supplier_key, material_key,
     warehouse_key, receipt_date_key, currency, received_quantity,
     unit_price, received_value)
SELECT gr.gr_id, gr.po_number, gr.item_number,
       s.supplier_key, m.material_key, w.warehouse_key,
       d.date_key, gr.currency, gr.received_quantity,
       gr.unit_price, gr.received_value
FROM staging.stg_goods_receipts AS gr
LEFT JOIN dw.dim_supplier AS s ON s.supplier_id = gr.supplier_id
LEFT JOIN dw.dim_material AS m ON m.material_id = gr.material_id
LEFT JOIN dw.dim_warehouse AS w ON w.warehouse_id = gr.warehouse_id
LEFT JOIN dw.dim_date AS d ON d.full_date = gr.receipt_date
WHERE TRUE
ON CONFLICT (gr_id) DO UPDATE SET
    po_number = EXCLUDED.po_number,
    item_number = EXCLUDED.item_number,
    supplier_key = EXCLUDED.supplier_key,
    material_key = EXCLUDED.material_key,
    warehouse_key = EXCLUDED.warehouse_key,
    receipt_date_key = EXCLUDED.receipt_date_key,
    currency = EXCLUDED.currency,
    received_quantity = EXCLUDED.received_quantity,
    unit_price = EXCLUDED.unit_price,
    received_value = EXCLUDED.received_value
"""


STAGING_STOCK_MOVEMENTS = """
INSERT INTO staging.stg_stock_movements
    (movement_id, movement_date, movement_type, movement_description,
     material_id, warehouse_id, quantity_change, reference_gr_id,
     reference_document)
SELECT UPPER(TRIM(movement_id)), movement_date, UPPER(TRIM(movement_type)),
       CASE UPPER(TRIM(movement_type))
           WHEN '101' THEN 'Goods Receipt'
           WHEN '201' THEN 'Goods Issue'
           WHEN '311' THEN 'Stock Transfer'
           ELSE 'Other Movement'
       END,
       UPPER(TRIM(material_id)), UPPER(TRIM(warehouse_id)),
       quantity_change, NULLIF(UPPER(TRIM(reference_gr_id)), ''),
       NULLIF(TRIM(reference_document), '')
FROM raw.stock_movements
WHERE TRUE
ON CONFLICT (movement_id) DO UPDATE SET
    movement_date = EXCLUDED.movement_date,
    movement_type = EXCLUDED.movement_type,
    movement_description = EXCLUDED.movement_description,
    material_id = EXCLUDED.material_id,
    warehouse_id = EXCLUDED.warehouse_id,
    quantity_change = EXCLUDED.quantity_change,
    reference_gr_id = EXCLUDED.reference_gr_id,
    reference_document = EXCLUDED.reference_document
"""

DW_STOCK_MOVEMENTS = """
INSERT INTO dw.fact_stock_movements
    (movement_id, movement_date_key, material_key, warehouse_key,
     movement_type, movement_description, quantity_change,
     reference_gr_id, reference_document)
SELECT st.movement_id, d.date_key, mat.material_key, wh.warehouse_key,
       st.movement_type, st.movement_description, st.quantity_change,
       st.reference_gr_id, st.reference_document
FROM staging.stg_stock_movements AS st
JOIN dw.dim_date AS d ON d.full_date = st.movement_date
JOIN dw.dim_material AS mat ON mat.material_id = st.material_id
JOIN dw.dim_warehouse AS wh ON wh.warehouse_id = st.warehouse_id
WHERE TRUE
ON CONFLICT (movement_id) DO UPDATE SET
    movement_date_key = EXCLUDED.movement_date_key,
    material_key = EXCLUDED.material_key,
    warehouse_key = EXCLUDED.warehouse_key,
    movement_type = EXCLUDED.movement_type,
    movement_description = EXCLUDED.movement_description,
    quantity_change = EXCLUDED.quantity_change,
    reference_gr_id = EXCLUDED.reference_gr_id,
    reference_document = EXCLUDED.reference_document
"""


def get_metrics(connection, source):
    if source == "raw":
        query = """
            SELECT COUNT(*) AS line_count,
                   COALESCE(SUM(i.quantity * i.unit_price), 0) AS total_value
            FROM raw.purchase_order_items i
            JOIN raw.purchase_order_headers h ON h.po_number = i.po_number
        """
    elif source == "staging":
        query = """
            SELECT COUNT(*) AS line_count,
                   COALESCE(SUM(po_line_value), 0) AS total_value
            FROM staging.stg_purchase_orders
        """
    else:
        query = """
            SELECT COUNT(*) AS line_count,
                   COALESCE(SUM(po_line_value), 0) AS total_value
            FROM dw.fact_purchase_orders
        """
    return connection.execute(text(query)).one()


def validate(connection):
    print("\nMASTER DATA VALIDATION")
    for name, raw_table, staging_table, dw_table in (
        ("Materials", "raw.materials", "staging.stg_materials", "dw.dim_material"),
        ("Suppliers", "raw.suppliers", "staging.stg_suppliers", "dw.dim_supplier"),
        ("Warehouses", "raw.warehouses", "staging.stg_warehouses", "dw.dim_warehouse"),
    ):
        counts = [connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
                  for table in (raw_table, staging_table, dw_table)]
        print(f"{name}: RAW={counts[0]}, STAGING={counts[1]}, DW={counts[2]}")
        if len(set(counts)) != 1:
            raise ValueError(f"{name} row counts do not match")

    print("\nPURCHASE ORDER VALIDATION")
    metrics = {name: get_metrics(connection, name)
               for name in ("raw", "staging", "dw")}
    for name, result in metrics.items():
        print(f"{name.upper()}: lines={result.line_count}, value={result.total_value:,.2f}")
    if len({result.line_count for result in metrics.values()}) != 1:
        raise ValueError("Purchase Order line counts do not match")
    if len({Decimal(str(result.total_value)).quantize(Decimal('0.01'))
            for result in metrics.values()}) != 1:
        raise ValueError("Purchase Order totals do not match")

    missing = connection.execute(text("""
        SELECT COUNT(*) FROM dw.fact_purchase_orders
        WHERE supplier_key IS NULL OR material_key IS NULL
           OR warehouse_key IS NULL OR order_date_key IS NULL
           OR expected_delivery_date_key IS NULL
    """)).scalar_one()
    print(f"Missing dimension/date keys: {missing}")
    if missing:
        raise ValueError("Purchase Orders have missing dimension/date keys")
    print("PURCHASE ORDER VALIDATION PASSED!")


    print("\nGOODS RECEIPTS VALIDATION")
    gr_metrics = {}
    for name, sql in (
        ("RAW", """
            SELECT COUNT(*) AS receipt_count,
                   COALESCE(SUM(gr.received_quantity * i.unit_price), 0) AS total_value
            FROM raw.goods_receipts gr
            LEFT JOIN raw.purchase_order_items i
              ON UPPER(TRIM(i.po_number)) = UPPER(TRIM(gr.po_number))
             AND i.item_number = gr.item_number
        """),
        ("STAGING", """
            SELECT COUNT(*) AS receipt_count,
                   COALESCE(SUM(received_value), 0) AS total_value
            FROM staging.stg_goods_receipts
        """),
        ("DW", """
            SELECT COUNT(*) AS receipt_count,
                   COALESCE(SUM(received_value), 0) AS total_value
            FROM dw.fact_goods_receipts
        """),
    ):
        row = connection.execute(text(sql)).one()
        gr_metrics[name] = row
        print(f"{name}: receipts={row.receipt_count}, value={row.total_value:,.2f}")

    if len({row.receipt_count for row in gr_metrics.values()}) != 1:
        raise ValueError("Goods Receipt row counts do not match")
    if len({Decimal(str(row.total_value)).quantize(Decimal('0.01'))
            for row in gr_metrics.values()}) != 1:
        raise ValueError("Goods Receipt values do not match")

    missing_gr = connection.execute(text("""
        SELECT COUNT(*)
        FROM staging.stg_goods_receipts st
        JOIN dw.fact_goods_receipts f ON f.gr_id = st.gr_id
        WHERE st.supplier_id IS NULL OR st.material_id IS NULL
           OR st.warehouse_id IS NULL OR st.currency IS NULL
           OR st.unit_price IS NULL OR st.received_value IS NULL
           OR f.supplier_key IS NULL OR f.material_key IS NULL
           OR f.warehouse_key IS NULL OR f.receipt_date_key IS NULL
           OR f.unit_price IS NULL OR f.received_value IS NULL
    """)).scalar_one()
    print(f"Goods Receipts with missing references/values: {missing_gr}")
    if missing_gr:
        raise ValueError("Goods Receipts have missing references, dimension keys or values")
    print("GOODS RECEIPTS VALIDATION PASSED!")


    print("\nSTOCK MOVEMENTS VALIDATION")
    movement_counts = {}
    for label, table in (
        ("RAW", "raw.stock_movements"),
        ("STAGING", "staging.stg_stock_movements"),
        ("DW", "dw.fact_stock_movements"),
    ):
        count = connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        movement_counts[label] = count
        print(f"{label}: movements={count}")
    if len(set(movement_counts.values())) != 1:
        raise ValueError("Stock Movement row counts do not match")

    # Compare every movement's ID, type, quantity and references, not just totals.
    mismatches = connection.execute(text("""
        SELECT COUNT(*) FROM raw.stock_movements AS r
        LEFT JOIN staging.stg_stock_movements AS s
            ON s.movement_id = UPPER(TRIM(r.movement_id))
        LEFT JOIN dw.fact_stock_movements AS f
            ON f.movement_id = UPPER(TRIM(r.movement_id))
        LEFT JOIN dw.dim_material AS mat ON mat.material_key = f.material_key
        LEFT JOIN dw.dim_warehouse AS wh ON wh.warehouse_key = f.warehouse_key
        LEFT JOIN dw.dim_date AS dt ON dt.date_key = f.movement_date_key
        WHERE s.movement_id IS NULL OR f.movement_id IS NULL
           OR s.movement_date IS DISTINCT FROM r.movement_date
           OR dt.full_date IS DISTINCT FROM r.movement_date
           OR s.movement_type IS DISTINCT FROM UPPER(TRIM(r.movement_type))
           OR f.movement_type IS DISTINCT FROM UPPER(TRIM(r.movement_type))
           OR s.material_id IS DISTINCT FROM UPPER(TRIM(r.material_id))
           OR mat.material_id IS DISTINCT FROM UPPER(TRIM(r.material_id))
           OR s.warehouse_id IS DISTINCT FROM UPPER(TRIM(r.warehouse_id))
           OR wh.warehouse_id IS DISTINCT FROM UPPER(TRIM(r.warehouse_id))
           OR s.quantity_change IS DISTINCT FROM r.quantity_change
           OR f.quantity_change IS DISTINCT FROM r.quantity_change
           OR f.reference_gr_id IS DISTINCT FROM NULLIF(UPPER(TRIM(r.reference_gr_id)), '')
           OR f.reference_document IS DISTINCT FROM NULLIF(TRIM(r.reference_document), '')
    """)).scalar_one()
    print(f"Movement rows with missing/mismatched references or values: {mismatches}")
    if mismatches:
        raise ValueError("Stock Movements have missing or mismatched records")

    movement_types = connection.execute(text("""
        SELECT movement_type, COUNT(*) AS records,
               COALESCE(SUM(quantity_change), 0) AS signed_quantity
        FROM dw.fact_stock_movements
        GROUP BY movement_type
        ORDER BY movement_type
    """)).all()
    for row in movement_types:
        print(f"Type {row.movement_type}: records={row.records}, signed_quantity={row.signed_quantity}")
    print("STOCK MOVEMENTS VALIDATION PASSED!")


def main():
    engine = get_engine()
    print("GLSS ETL: RAW -> STAGING -> DATA WAREHOUSE")
    try:
        # One transaction: all refreshes commit together or roll back together.
        with engine.begin() as connection:
            for label, sql in (
                ("STAGING materials", STAGING_MATERIALS),
                ("STAGING suppliers", STAGING_SUPPLIERS),
                ("STAGING warehouses", STAGING_WAREHOUSES),
                ("DW material dimension", DIM_MATERIAL),
                ("DW supplier dimension", DIM_SUPPLIER),
                ("DW warehouse dimension", DIM_WAREHOUSE),
                ("STAGING purchase orders", STAGING_PURCHASE_ORDERS),
                ("DW purchase order fact", DW_PURCHASE_ORDERS),
                ("STAGING goods receipts", STAGING_GOODS_RECEIPTS),
                ("DW goods receipts fact", DW_GOODS_RECEIPTS),
                ("STAGING stock movements", STAGING_STOCK_MOVEMENTS),
                ("DW stock movements fact", DW_STOCK_MOVEMENTS),
            ):
                connection.execute(text(sql))
                print(f"{label} refreshed successfully!")
            validate(connection)
        print("\nGLSS ETL COMPLETED SUCCESSFULLY!")
    except Exception as error:
        print(f"\nETL FAILED; transaction rolled back: {error}")
        raise


if __name__ == "__main__":
    main()

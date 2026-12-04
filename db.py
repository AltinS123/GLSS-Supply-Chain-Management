
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
import pandas as pd


# PostgreSQL connection
@st.cache_resource
def get_engine():
    db = st.secrets["postgres"]

    url = URL.create(
        drivername="postgresql+psycopg",
        username=db["user"],
        password=db["password"],
        host=db["host"],
        port=int(db["port"]),
        database=db["database"]
    )

    # Local PostgreSQL keeps its existing connection settings.
    # Remote databases must use verified TLS.
    host = str(db["host"]).strip().lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return create_engine(url, pool_pre_ping=True)

    import certifi

    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={
            "sslmode": "verify-full",
            "sslrootcert": certifi.where(),
            "channel_binding": "require",
            "connect_timeout": 30,
        },
    )


# Load suppliers
def load_suppliers():
    engine = get_engine()

    query = text("""
        SELECT *
        FROM raw.suppliers
        ORDER BY supplier_id
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)


# Load purchase orders
def load_purchase_orders():
    engine = get_engine()

    query = text("""
        SELECT
            h.po_number,
            h.supplier_id,
            s.supplier_name,
            h.order_date,
            h.expected_delivery_date,
h.po_status AS status,
            h.currency,
            i.item_number,
            i.material_id,
            m.material_description,
            i.warehouse_id,
            i.quantity,
            i.unit_price,
            i.quantity * i.unit_price AS line_total

        FROM raw.purchase_order_headers h

        JOIN raw.suppliers s
            ON h.supplier_id = s.supplier_id

        JOIN raw.purchase_order_items i
            ON h.po_number = i.po_number

        JOIN raw.materials m
            ON i.material_id = m.material_id

        ORDER BY
            h.po_number,
            i.item_number
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

# Load materials for Purchase Order creation
def load_materials():
    engine = get_engine()

    query = text("""
        SELECT
            material_id,
            material_description,
            category,
            unit_of_measure,
            standard_price
        FROM raw.materials
        ORDER BY material_id
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)


# Load warehouses for Purchase Order creation
def load_warehouses():
    engine = get_engine()

    query = text("""
        SELECT *
        FROM raw.warehouses
        ORDER BY warehouse_id
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation


def create_purchase_order(
    supplier_id,
    material_id,
    warehouse_id,
    quantity,
    unit_price
):
    from auth import require_admin, write_audit
    identity = require_admin(get_engine())

    engine = get_engine()

    quantity = Decimal(str(quantity))
    unit_price = Decimal(str(unit_price))

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero.")

    if unit_price <= 0:
        raise ValueError("Unit price must be greater than zero.")

    with engine.begin() as connection:

        # Prevent simultaneous PO number generation
        connection.execute(
            text("SELECT pg_advisory_xact_lock(987654321)")
        )

        # Validate selected master data
        for table, column, value in [
            ("suppliers", "supplier_id", supplier_id),
            ("materials", "material_id", material_id),
            ("warehouses", "warehouse_id", warehouse_id)
        ]:
            exists = connection.execute(
                text(f"""
                    SELECT 1
                    FROM raw.{table}
                    WHERE {column} = :value
                """),
                {"value": value}
            ).scalar()

            if not exists:
                raise ValueError(
                    f"Invalid {column}: {value}"
                )

        # Generate next PO number
        next_number = connection.execute(
            text("""
                SELECT COALESCE(
                    MAX(
                        CAST(
                            SUBSTRING(po_number FROM 3)
                            AS INTEGER
                        )
                    ),
                    0
                ) + 1
                FROM raw.purchase_order_headers
                WHERE po_number ~ '^PO[0-9]+$'
            """)
        ).scalar_one()

        po_number = f"PO{next_number:04d}"

        order_date = date.today()
        delivery_date = order_date + timedelta(days=7)

        # Insert PO header
        connection.execute(
            text("""
                INSERT INTO raw.purchase_order_headers (
                    po_number,
                    supplier_id,
                    order_date,
                    expected_delivery_date,
                    po_status,
                    currency
                )
                VALUES (
                    :po_number,
                    :supplier_id,
                    :order_date,
                    :delivery_date,
                    'Open',
                    'USD'
                )
            """),
            {
                "po_number": po_number,
                "supplier_id": supplier_id,
                "order_date": order_date,
                "delivery_date": delivery_date
            }
        )

        # Insert PO item
        connection.execute(
            text("""
                INSERT INTO raw.purchase_order_items (
                    po_number,
                    item_number,
                    material_id,
                    warehouse_id,
                    quantity,
                    unit_price
                )
                VALUES (
                    :po_number,
                    10,
                    :material_id,
                    :warehouse_id,
                    :quantity,
                    :unit_price
                )
            """),
            {
                "po_number": po_number,
                "material_id": material_id,
                "warehouse_id": warehouse_id,
                "quantity": quantity,
                "unit_price": unit_price
            }
        )

        write_audit(connection, identity["user_id"], "CREATE_PO", "PURCHASE_ORDER", po_number)

    return po_number

def create_purchase_order_multi(
    supplier_id,
    items,
    expected_delivery_date
):
    from auth import require_admin, write_audit
    identity = require_admin(get_engine())

    engine = get_engine()

    if not items:
        raise ValueError(
            "A Purchase Order must contain at least one item."
        )

    if not supplier_id:
        raise ValueError("Please select a supplier.")

    if expected_delivery_date < date.today():
        raise ValueError(
            "Expected delivery date cannot be in the past."
        )

    # Validate all items before writing to database
    validated_items = []

    for item in items:
        quantity = Decimal(str(item["quantity"]))
        unit_price = Decimal(str(item["unit_price"]))

        if not quantity.is_finite() or quantity <= 0:
            raise ValueError(
                "Each item must have a valid positive quantity."
            )

        if not unit_price.is_finite() or unit_price <= 0:
            raise ValueError(
                "Each item must have a valid positive unit price."
            )

        validated_items.append({
            "material_id": item["material_id"],
            "warehouse_id": item["warehouse_id"],
            "quantity": quantity,
            "unit_price": unit_price
        })

    with engine.begin() as connection:

        # Lock automatic PO number generation
        connection.execute(
            text("SELECT pg_advisory_xact_lock(987654321)")
        )

        # Check supplier
        supplier_exists = connection.execute(
            text("""
                SELECT 1
                FROM raw.suppliers
                WHERE supplier_id = :supplier_id
            """),
            {"supplier_id": supplier_id}
        ).scalar()

        if not supplier_exists:
            raise ValueError("Supplier does not exist.")

        # Check every material and warehouse
        for item in validated_items:
            for table, column, value in [
                ("materials", "material_id", item["material_id"]),
                ("warehouses", "warehouse_id", item["warehouse_id"])
            ]:
                exists = connection.execute(
                    text(f"""
                        SELECT 1
                        FROM raw.{table}
                        WHERE {column} = :value
                    """),
                    {"value": value}
                ).scalar()

                if not exists:
                    raise ValueError(
                        f"Invalid {column}: {value}"
                    )

        # Generate next PO number
        next_number = connection.execute(
            text("""
                SELECT COALESCE(
                    MAX(
                        CAST(
                            SUBSTRING(po_number FROM 3)
                            AS INTEGER
                        )
                    ),
                    0
                ) + 1
                FROM raw.purchase_order_headers
                WHERE po_number ~ '^PO[0-9]+$'
            """)
        ).scalar_one()

        po_number = f"PO{next_number:04d}"

        # Save PO header
        connection.execute(
            text("""
                INSERT INTO raw.purchase_order_headers (
                    po_number,
                    supplier_id,
                    order_date,
                    expected_delivery_date,
                    po_status,
                    currency
                )
                VALUES (
                    :po_number,
                    :supplier_id,
                    :order_date,
                    :delivery_date,
                    'Open',
                    'USD'
                )
            """),
            {
                "po_number": po_number,
                "supplier_id": supplier_id,
                "order_date": date.today(),
                "delivery_date": expected_delivery_date
            }
        )

        # Save multiple PO items
        for index, item in enumerate(
            validated_items,
            start=1
        ):
            connection.execute(
                text("""
                    INSERT INTO raw.purchase_order_items (
                        po_number,
                        item_number,
                        material_id,
                        warehouse_id,
                        quantity,
                        unit_price
                    )
                    VALUES (
                        :po_number,
                        :item_number,
                        :material_id,
                        :warehouse_id,
                        :quantity,
                        :unit_price
                    )
                """),
                {
                    "po_number": po_number,
                    "item_number": index * 10,
                    **item
                }
            )

        write_audit(connection, identity["user_id"], "CREATE_PO", "PURCHASE_ORDER", po_number)

    return po_number

# ============================================================
# GOODS RECEIPTS (MOVEMENT 101)
# ============================================================

def load_open_po_items():
    """
    Load PO items that still have outstanding quantities.
    Supports full and partial Goods Receipts.
    """
    engine = get_engine()

    query = text("""
        SELECT
            h.po_number,
            h.supplier_id,
            s.supplier_name,
            i.item_number,
            i.material_id,
            m.material_description,
            i.warehouse_id,
            i.quantity AS ordered_quantity,
            COALESCE(SUM(gr.received_quantity), 0)
                AS received_quantity,
            i.quantity
                - COALESCE(SUM(gr.received_quantity), 0)
                AS remaining_quantity,
            i.unit_price
        FROM raw.purchase_order_headers h
        JOIN raw.purchase_order_items i
            ON h.po_number = i.po_number
        JOIN raw.suppliers s
            ON h.supplier_id = s.supplier_id
        JOIN raw.materials m
            ON i.material_id = m.material_id
        LEFT JOIN raw.goods_receipts gr
            ON gr.po_number = i.po_number
           AND gr.item_number = i.item_number
        WHERE h.po_status IN ('Open', 'Partially Received')
        GROUP BY
            h.po_number,
            h.supplier_id,
            s.supplier_name,
            i.item_number,
            i.material_id,
            m.material_description,
            i.warehouse_id,
            i.quantity,
            i.unit_price
        HAVING
            i.quantity - COALESCE(
                SUM(gr.received_quantity), 0
            ) > 0
        ORDER BY h.po_number, i.item_number
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)


def create_goods_receipt(
    po_number,
    item_number,
    received_quantity
):
    """
    Create one Goods Receipt and its movement 101.

    Both inserts are performed in one transaction.
    """
    from auth import require_admin, write_audit
    identity = require_admin(get_engine())


    engine = get_engine()

    quantity = Decimal(str(received_quantity))

    if not quantity.is_finite() or quantity <= 0:
        raise ValueError(
            "Received quantity must be a positive number."
        )

    with engine.begin() as connection:

        # Serialize Goods Receipt creation.
        # This protects ID generation and outstanding quantities.
        connection.execute(
            text("SELECT pg_advisory_xact_lock(987654322)")
        )

        # Lock the selected PO line during receiving.
        po_item = connection.execute(
            text("""
                SELECT
                    i.po_number,
                    i.item_number,
                    i.material_id,
                    i.warehouse_id,
                    i.quantity AS ordered_quantity,
                    h.po_status
                FROM raw.purchase_order_items i
                JOIN raw.purchase_order_headers h
                    ON h.po_number = i.po_number
                WHERE i.po_number = :po_number
                  AND i.item_number = :item_number
                FOR UPDATE OF i, h
            """),
            {
                "po_number": po_number,
                "item_number": item_number
            }
        ).mappings().first()

        if po_item is None:
            raise ValueError(
                "Purchase Order item does not exist."
            )

        if po_item["po_status"] not in ("Open", "Partially Received"):
            raise ValueError(
                "Purchase Order is not open for receiving."
            )

        # Calculate previously received quantity.
        already_received = connection.execute(
            text("""
                SELECT COALESCE(
                    SUM(received_quantity), 0
                )
                FROM raw.goods_receipts
                WHERE po_number = :po_number
                  AND item_number = :item_number
            """),
            {
                "po_number": po_number,
                "item_number": item_number
            }
        ).scalar_one()

        remaining = (
            Decimal(str(po_item["ordered_quantity"]))
            - Decimal(str(already_received))
        )

        if quantity > remaining:
            raise ValueError(
                f"Cannot receive {quantity}. "
                f"Only {remaining} remains outstanding."
            )

        # Generate next Goods Receipt ID.
        next_gr_number = connection.execute(
            text("""
                SELECT COALESCE(
                    MAX(
                        CAST(SUBSTRING(gr_id FROM 3)
                        AS INTEGER)
                    ), 0
                ) + 1
                FROM raw.goods_receipts
                WHERE gr_id ~ '^GR[0-9]+$'
            """)
        ).scalar_one()

        gr_id = f"GR{next_gr_number:04d}"

        # Follow the existing movement ID convention.
        movement_id = f"SM-{gr_id}"

        movement_exists = connection.execute(
            text("""
                SELECT 1
                FROM raw.stock_movements
                WHERE movement_id = :movement_id
            """),
            {"movement_id": movement_id}
        ).scalar()

        if movement_exists:
            raise ValueError(
                f"Movement ID {movement_id} already exists."
            )

        # Insert Goods Receipt.
        connection.execute(
            text("""
                INSERT INTO raw.goods_receipts (
                    gr_id,
                    po_number,
                    item_number,
                    receipt_date,
                    received_quantity
                )
                VALUES (
                    :gr_id,
                    :po_number,
                    :item_number,
                    :receipt_date,
                    :received_quantity
                )
            """),
            {
                "gr_id": gr_id,
                "po_number": po_number,
                "item_number": item_number,
                "receipt_date": date.today(),
                "received_quantity": quantity
            }
        )

        # Insert corresponding stock movement 101.
        connection.execute(
            text("""
                INSERT INTO raw.stock_movements (
                    movement_id,
                    movement_date,
                    movement_type,
                    material_id,
                    warehouse_id,
                    quantity_change,
                    reference_gr_id,
                    reference_document
                )
                VALUES (
                    :movement_id,
                    :movement_date,
                    '101',
                    :material_id,
                    :warehouse_id,
                    :quantity_change,
                    :reference_gr_id,
                    :reference_document
                )
            """),
            {
                "movement_id": movement_id,
                "movement_date": date.today(),
                "material_id": po_item["material_id"],
                "warehouse_id": po_item["warehouse_id"],
                "quantity_change": quantity,
                "reference_gr_id": gr_id,
                "reference_document": po_number
            }
        )

        write_audit(connection, identity["user_id"], "GOODS_RECEIPT", "GOODS_RECEIPT", gr_id)

    return gr_id, movement_id

# ============================================================
# GOODS RECEIPT HISTORY
# ============================================================

def load_goods_receipt_history():
    engine = get_engine()

    query = text("""
        SELECT
            gr.gr_id,
            gr.receipt_date,
            gr.po_number,
            gr.item_number,
            s.supplier_name,
            i.material_id,
            m.material_description,
            i.warehouse_id,
            gr.received_quantity,
            i.unit_price,
            gr.received_quantity * i.unit_price
                AS received_value,
            sm.movement_id,
            sm.movement_type
        FROM raw.goods_receipts gr
        JOIN raw.purchase_order_items i
            ON gr.po_number = i.po_number
           AND gr.item_number = i.item_number
        JOIN raw.purchase_order_headers h
            ON gr.po_number = h.po_number
        JOIN raw.suppliers s
            ON h.supplier_id = s.supplier_id
        JOIN raw.materials m
            ON i.material_id = m.material_id
        LEFT JOIN raw.stock_movements sm
            ON sm.reference_gr_id = gr.gr_id
           AND sm.movement_type = '101'
        ORDER BY gr.receipt_date DESC, gr.gr_id DESC
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

# ============================================================
# GOODS ISSUES (MOVEMENT 201)
# ============================================================

def load_available_stock():
    """
    Calculate available inventory by material and warehouse.
    """
    engine = get_engine()

    query = text("""
        SELECT
            sm.material_id,
            m.material_description,
            sm.warehouse_id,
            w.warehouse_name,
            m.unit_of_measure,
            SUM(sm.quantity_change) AS available_quantity
        FROM raw.stock_movements sm
        JOIN raw.materials m
            ON sm.material_id = m.material_id
        JOIN raw.warehouses w
            ON sm.warehouse_id = w.warehouse_id
        GROUP BY
            sm.material_id,
            m.material_description,
            sm.warehouse_id,
            w.warehouse_name,
            m.unit_of_measure
        HAVING SUM(sm.quantity_change) > 0
        ORDER BY
            sm.warehouse_id,
            sm.material_id
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)


def create_goods_issue(
    material_id,
    warehouse_id,
    issue_quantity
):
    """
    Post a Goods Issue (movement 201).

    A negative stock movement is created only when
    sufficient inventory is available.
    """
    from auth import require_admin, write_audit
    identity = require_admin(get_engine())


    engine = get_engine()

    try:
        quantity = Decimal(str(issue_quantity))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Invalid issue quantity.")

    if not quantity.is_finite() or quantity <= 0:
        raise ValueError(
            "Issue quantity must be greater than zero."
        )

    with engine.begin() as connection:

        # Serialize Goods Issue posting through this function.
        connection.execute(
            text("SELECT pg_advisory_xact_lock(987654323)")
        )

        # Check available stock inside the transaction.
        available = connection.execute(
            text("""
                SELECT COALESCE(
                    SUM(quantity_change), 0
                )
                FROM raw.stock_movements
                WHERE material_id = :material_id
                  AND warehouse_id = :warehouse_id
            """),
            {
                "material_id": material_id,
                "warehouse_id": warehouse_id
            }
        ).scalar_one()

        available = Decimal(str(available))

        if quantity > available:
            raise ValueError(
                f"Insufficient stock. Available: {available}, "
                f"requested: {quantity}."
            )

        # Generate the next Goods Issue number.
        next_gi_number = connection.execute(
            text("""
                SELECT COALESCE(
                    MAX(
                        CAST(
                            SUBSTRING(
                                reference_document FROM 3
                            ) AS INTEGER
                        )
                    ), 0
                ) + 1
                FROM raw.stock_movements
                WHERE movement_type = '201'
                  AND reference_document ~ '^GI[0-9]+$'
            """)
        ).scalar_one()

        gi_number = f"GI{next_gi_number:04d}"
        movement_id = f"SM-{gi_number}"

        # Insert the negative stock movement.
        connection.execute(
            text("""
                INSERT INTO raw.stock_movements (
                    movement_id,
                    movement_date,
                    movement_type,
                    material_id,
                    warehouse_id,
                    quantity_change,
                    reference_gr_id,
                    reference_document
                )
                VALUES (
                    :movement_id,
                    :movement_date,
                    '201',
                    :material_id,
                    :warehouse_id,
                    :quantity_change,
                    NULL,
                    :reference_document
                )
            """),
            {
                "movement_id": movement_id,
                "movement_date": date.today(),
                "material_id": material_id,
                "warehouse_id": warehouse_id,
                "quantity_change": -quantity,
                "reference_document": gi_number
            }
        )

        write_audit(connection, identity["user_id"], "GOODS_ISSUE", "GOODS_ISSUE", gi_number)

    return gi_number, movement_id

# ============================================================
# GOODS ISSUE HISTORY (MOVEMENT 201)
# ============================================================

def load_goods_issue_history():
    """
    Retrieve Goods Issue transactions from stock movements.
    Read-only: does not modify inventory.
    """

    engine = get_engine()

    query = text("""
        SELECT
            sm.reference_document AS gi_number,
            sm.movement_id,
            sm.movement_date AS issue_date,
            sm.material_id,
            m.material_description,
            sm.warehouse_id,
            w.warehouse_name,
            m.unit_of_measure,
            ABS(sm.quantity_change) AS issued_quantity,
            sm.movement_type
        FROM raw.stock_movements sm
        JOIN raw.materials m
            ON sm.material_id = m.material_id
        JOIN raw.warehouses w
            ON sm.warehouse_id = w.warehouse_id
        WHERE sm.movement_type = '201'
        ORDER BY sm.movement_date DESC, sm.movement_id DESC
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

# ============================================================
# STOCK TRANSFERS (311)
# ============================================================

def create_stock_transfer(
    material_id,
    source_warehouse,
    destination_warehouse,
    transfer_quantity
):
    from auth import require_admin, write_audit
    identity = require_admin(get_engine())

    engine = get_engine()

    try:
        quantity = Decimal(str(transfer_quantity))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid transfer quantity.")

    if not quantity.is_finite() or quantity <= 0:
        raise ValueError("Transfer quantity must be positive.")

    if source_warehouse == destination_warehouse:
        raise ValueError(
            "Source and destination warehouses must be different."
        )

    with engine.begin() as connection:

        # Share the same lock used by Goods Issues.
        # Prevent simultaneous GI/transfer operations
        # from consuming the same available stock.
        connection.execute(
            text("SELECT pg_advisory_xact_lock(987654323)")
        )

        material_exists = connection.execute(
            text("""
                SELECT 1 FROM raw.materials
                WHERE material_id = :material_id
            """),
            {"material_id": material_id}
        ).scalar()

        if not material_exists:
            raise ValueError("Material does not exist.")

        for warehouse_id in [
            source_warehouse, destination_warehouse
        ]:
            exists = connection.execute(
                text("""
                    SELECT 1 FROM raw.warehouses
                    WHERE warehouse_id = :warehouse_id
                """),
                {"warehouse_id": warehouse_id}
            ).scalar()

            if not exists:
                raise ValueError(
                    f"Warehouse {warehouse_id} does not exist."
                )

        available = connection.execute(
            text("""
                SELECT COALESCE(SUM(quantity_change), 0)
                FROM raw.stock_movements
                WHERE material_id = :material_id
                  AND warehouse_id = :warehouse_id
            """),
            {
                "material_id": material_id,
                "warehouse_id": source_warehouse
            }
        ).scalar_one()

        available = Decimal(str(available))

        if quantity > available:
            raise ValueError(
                f"Insufficient stock. Available: {available}"
            )

        next_number = connection.execute(
            text("""
                SELECT COALESCE(
                    MAX(
                        CAST(
                            SUBSTRING(
                                reference_document FROM 3
                            ) AS INTEGER
                        )
                    ), 0
                ) + 1
                FROM raw.stock_movements
                WHERE movement_type = '311'
                  AND reference_document ~ '^TR[0-9]+$'
            """)
        ).scalar_one()

        transfer_number = f"TR{next_number:04d}"

        movements = [
            {
                "movement_id": f"SM-{transfer_number}-OUT",
                "warehouse_id": source_warehouse,
                "quantity_change": -quantity
            },
            {
                "movement_id": f"SM-{transfer_number}-IN",
                "warehouse_id": destination_warehouse,
                "quantity_change": quantity
            }
        ]

        for movement in movements:
            connection.execute(
                text("""
                    INSERT INTO raw.stock_movements (
                        movement_id,
                        movement_date,
                        movement_type,
                        material_id,
                        warehouse_id,
                        quantity_change,
                        reference_gr_id,
                        reference_document
                    )
                    VALUES (
                        :movement_id,
                        :movement_date,
                        '311',
                        :material_id,
                        :warehouse_id,
                        :quantity_change,
                        NULL,
                        :reference_document
                    )
                """),
                {
                    **movement,
                    "movement_date": date.today(),
                    "material_id": material_id,
                    "reference_document": transfer_number
                }
            )

        write_audit(connection, identity["user_id"], "STOCK_TRANSFER", "STOCK_TRANSFER", transfer_number)

    return transfer_number


# ============================================================
# STOCK TRANSFER HISTORY
# ============================================================

def load_stock_transfer_history():
    engine = get_engine()

    query = text("""
        SELECT
            sm.reference_document AS transfer_number,
            MAX(sm.movement_date) AS transfer_date,
            sm.material_id,
            m.material_description,
            m.unit_of_measure,
            MAX(CASE
                WHEN sm.quantity_change < 0
                THEN sm.warehouse_id
            END) AS source_warehouse,
            MAX(CASE
                WHEN sm.quantity_change > 0
                THEN sm.warehouse_id
            END) AS destination_warehouse,
            SUM(CASE
                WHEN sm.quantity_change > 0
                THEN sm.quantity_change
                ELSE 0
            END) AS transferred_quantity
        FROM raw.stock_movements sm
        JOIN raw.materials m
            ON sm.material_id = m.material_id
        WHERE sm.movement_type = '311'
        GROUP BY
            sm.reference_document,
            sm.material_id,
            m.material_description,
            m.unit_of_measure
        HAVING COUNT(*) = 2
           AND SUM(sm.quantity_change) = 0
        ORDER BY transfer_date DESC, transfer_number DESC
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)


# ============================================================
# INVENTORY OVERVIEW AND VALUATION
# ============================================================

def load_inventory_overview():
    engine = get_engine()

    query = text("""
        SELECT
            m.material_id,
            m.material_description,
            m.category,
            m.unit_of_measure,
            w.warehouse_id,
            w.warehouse_name,
            COALESCE(
                SUM(sm.quantity_change), 0
            ) AS stock_quantity,
            m.standard_price,
            COALESCE(
                SUM(sm.quantity_change), 0
            ) * COALESCE(m.standard_price, 0)
                AS stock_value
        FROM raw.materials m
        CROSS JOIN raw.warehouses w
        LEFT JOIN raw.stock_movements sm
            ON sm.material_id = m.material_id
           AND sm.warehouse_id = w.warehouse_id
        GROUP BY
            m.material_id,
            m.material_description,
            m.category,
            m.unit_of_measure,
            w.warehouse_id,
            w.warehouse_name,
            m.standard_price
        HAVING COALESCE(
            SUM(sm.quantity_change), 0
        ) <> 0
        ORDER BY w.warehouse_id, m.material_id
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

# ============================================================
# TRANSACTION HISTORY — ALL STOCK MOVEMENTS
# ============================================================

def load_transaction_history():
    """
    Load all warehouse stock movements (101, 201, 311).
    Read-only: does not modify inventory.
    """
    engine = get_engine()

    query = text("""
        SELECT
            sm.movement_id,
            sm.movement_date,
            sm.movement_type,
            CASE
                WHEN sm.movement_type = '101'
                    THEN 'Goods Receipt'
                WHEN sm.movement_type = '201'
                    THEN 'Goods Issue'
                WHEN sm.movement_type = '311'
                    THEN 'Stock Transfer'
                ELSE 'Other'
            END AS movement_description,
            sm.material_id,
            m.material_description,
            m.category,
            m.unit_of_measure,
            sm.warehouse_id,
            w.warehouse_name,
            sm.quantity_change,
            sm.reference_document,
            sm.reference_gr_id,
            CASE
                WHEN sm.quantity_change > 0
                    THEN 'IN'
                ELSE 'OUT'
            END AS direction
        FROM raw.stock_movements sm
        JOIN raw.materials m
            ON sm.material_id = m.material_id
        JOIN raw.warehouses w
            ON sm.warehouse_id = w.warehouse_id
        ORDER BY
            sm.movement_date DESC,
            sm.movement_id DESC
    """)

    with engine.connect() as connection:
        return pd.read_sql(query, connection)

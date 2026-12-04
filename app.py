import logging
import streamlit as st
import pandas as pd
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from sqlalchemy import text
from db import get_engine

from db import (
    load_suppliers,
    load_purchase_orders,
    load_materials,
    load_warehouses,
    create_purchase_order_multi,
    load_open_po_items,
    create_goods_receipt,
    load_goods_receipt_history,
    load_available_stock,
    create_goods_issue,
    load_goods_issue_history,
    create_stock_transfer,
    load_stock_transfer_history,
    load_inventory_overview,
    load_transaction_history,
)

from auth import require_login, logout

st.set_page_config(page_title="GLSS Supply Chain Management", page_icon="📦", layout="wide")
try:
    identity = require_login(get_engine())
except Exception as error:
    logging.getLogger("glss").error("Authentication unavailable: %s", type(error).__name__)
    st.error("Sign-in is temporarily unavailable. Please try again later.")
    st.stop()
role = identity["role"]
st.title("📦 GLSS Supply Chain Management System")
st.sidebar.success(f"Signed in: {identity['username']} ({role})")
if st.sidebar.button("Log out"):
    try:
        logout(get_engine())
    except Exception as error:
        logging.getLogger("glss").error("Logout failed: %s", type(error).__name__)
        st.session_state.clear()
    st.rerun()

ADMIN_MODULES = [
    "Dashboard", "Master Data", "Purchase Orders", "Goods Receipts (101)",
    "Goods Issues (201)", "Stock Transfers (311)", "Inventory Overview",
    "Transaction History", "Reports & Analytics",
]
MANAGEMENT_MODULES = [
    "Dashboard", "Master Data", "Purchase Orders", "Inventory Overview",
    "Transaction History", "Reports & Analytics",
]
allowed_modules = ADMIN_MODULES if role == "Admin" else MANAGEMENT_MODULES
st.sidebar.title("GLSS Navigation")
module = st.sidebar.radio("Select Module", allowed_modules)
if module not in allowed_modules:
    st.error("Access denied")
    st.stop()
st.header(module)
if role == "Management":
    st.info("Management account — read-only access")


def blank_po_items():
    return pd.DataFrame([{
        "Material": None,
        "Warehouse": None,
        "Quantity": 1.0,
        "Unit Price": 1.0,
    }])



if module == "Dashboard":
    st.subheader("GLSS Executive Dashboard — Management Overview")
    st.caption("Data Warehouse snapshot: figures reflect the last successful ETL refresh, not necessarily live operational transactions.")

    # Explicitly allowlisted views. Never insert user input into SQL identifiers.
    dashboard_views = {
        "po": "dw.vw_all_purchase_orders",
        "open_po": "dw.vw_open_purchase_orders",
        "inventory": "dw.vw_advanced_inventory_analytics",
        "consumption": "dw.vw_inventory_consumption_analytics",
        "warehouse": "dw.vw_warehouse_performance",
        "suppliers": "dw.vw_supplier_performance",
        "receipts": "dw.vw_goods_receipts_analysis",
        "issues": "dw.vw_goods_issues_analysis",
        "transfers": "dw.vw_stock_transfers_analysis",
    }

    try:
        engine = get_engine()
        with engine.connect() as connection:
            data = {
                key: pd.read_sql_query(text(f"SELECT * FROM {view}"), connection)
                for key, view in dashboard_views.items()
            }

        po = data["po"]
        open_po = data["open_po"]
        inventory = data["inventory"]
        consumption = data["consumption"]
        warehouses = data["warehouse"]
        suppliers = data["suppliers"]
        receipts = data["receipts"]
        issues = data["issues"]
        transfers = data["transfers"]

        numeric_columns = {
            "po": ["po_line_value", "outstanding_value"],
            "open_po": ["outstanding_value"],
            "inventory": ["stock_quantity", "stock_value"],
            "consumption": ["consumption_value"],
            "warehouse": ["total_stock_value", "consumption_value"],
            "suppliers": ["ordered_value", "received_value_at_po_price", "outstanding_value",
                          "completed_lines_with_delivery_result", "on_time_completed_lines"],
            "receipts": ["received_value"],
        }
        for key, columns in numeric_columns.items():
            for column in columns:
                data[key][column] = pd.to_numeric(data[key][column], errors="coerce").fillna(0)

        st.markdown("#### Management filters")
        f1, f2 = st.columns(2)
        with f1:
            warehouse_filter = st.selectbox(
                "Warehouse", ["All"] + sorted(inventory["warehouse_name"].dropna().unique().tolist()),
                key="exec_wh_filter",
            )
        with f2:
            material_filter = st.selectbox(
                "Material", ["All"] + sorted(inventory["material_description"].dropna().unique().tolist()),
                key="exec_material_filter",
            )

        # Warehouse and material filters apply only to datasets with those dimensions.
        # Supplier scorecard is global because its view is aggregated by supplier, not warehouse.
        def scoped(frame):
            result = frame.copy()
            if warehouse_filter != "All" and "warehouse_name" in result.columns:
                result = result[result["warehouse_name"] == warehouse_filter]
            if material_filter != "All" and "material_description" in result.columns:
                result = result[result["material_description"] == material_filter]
            return result

        po_f = scoped(po)
        open_po_f = scoped(open_po)
        inventory_f = scoped(inventory)
        consumption_f = scoped(consumption)
        receipts_f = scoped(receipts)
        issues_f = scoped(issues)
        transfers_f = scoped(transfers)
        if warehouse_filter != "All" and "warehouse_name" in transfers_f.columns:
            transfers_f = transfers_f[transfers_f["warehouse_name"] == warehouse_filter]

        st.markdown("#### Procurement")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Purchase Orders", int(po_f["po_number"].nunique()))
        c2.metric("PO Value (USD)", f"${po_f['po_line_value'].sum():,.2f}")
        c3.metric("Outstanding Value (USD)", f"${open_po_f['outstanding_value'].sum():,.2f}")
        c4.metric("Open PO Lines", len(open_po_f))

        st.markdown("#### Inventory")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Inventory Value (USD)", f"${inventory_f['stock_value'].sum():,.2f}")
        c2.metric("Materials in Stock", int(inventory_f.loc[inventory_f['stock_quantity'] > 0, 'material_id'].nunique()))
        c3.metric("Active Warehouses", int(inventory_f.loc[inventory_f['stock_quantity'] > 0, 'warehouse_id'].nunique()))
        c4.metric("Low Stock (Demo)", int((inventory_f['stock_status'] == 'Low Stock').sum()))
        st.caption("Low stock uses the demonstration threshold of 10 units per material–warehouse pair; it is not an approved reorder level.")

        st.markdown("#### Warehouse operations")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Goods Receipts", len(receipts_f))
        c2.metric("Goods Issues", len(issues_f))
        c3.metric("Transfer Movement Legs", len(transfers_f))
        c4.metric("Consumption Value (USD)", f"${consumption_f['consumption_value'].sum():,.2f}")
        st.caption("Transfers are counted as ledger legs (normally two per transfer). Consumption uses standard prices; quantities are not added across different units of measure.")

        st.divider()
        left, right = st.columns(2)
        with left:
            st.subheader("Inventory Value by Warehouse")
            if inventory_f.empty:
                st.info("No inventory matches the selected filters.")
            else:
                st.bar_chart(inventory_f.groupby("warehouse_name")["stock_value"].sum())
        with right:
            st.subheader("Inventory Value by Material")
            if inventory_f.empty:
                st.info("No inventory matches the selected filters.")
            else:
                st.bar_chart(inventory_f.groupby("material_description")["stock_value"].sum())

        left, right = st.columns(2)
        with left:
            st.subheader("Purchase Order Value by Supplier")
            if po_f.empty:
                st.info("No purchase orders match the selected filters.")
            else:
                st.bar_chart(po_f.groupby("supplier_name")["po_line_value"].sum())
        with right:
            st.subheader("Consumption Value by Material")
            if consumption_f.empty:
                st.info("No consumption matches the selected filters.")
            else:
                st.bar_chart(consumption_f.groupby("material_description")["consumption_value"].sum())

        st.divider()
        st.subheader("Warehouse Performance")
        # For unfiltered overview use the validated warehouse-level view.
        # When a material is selected, aggregate filtered inventory/consumption instead.
        if warehouse_filter == "All" and material_filter == "All":
            wh_summary = warehouses.copy()
        else:
            wh_summary = inventory_f.groupby(
                ["warehouse_id", "warehouse_name", "region"], as_index=False
            ).agg(
                materials_in_stock=("material_id", "nunique"),
                inventory_records=("material_id", "size"),
                total_stock_value=("stock_value", "sum"),
                low_stock_records=("stock_status", lambda values: (values == "Low Stock").sum()),
            )
            if not consumption_f.empty:
                issue_summary = consumption_f.groupby("warehouse_id", as_index=False).agg(
                    goods_issue_records=("movement_id", "size"),
                    consumption_value=("consumption_value", "sum"),
                )
                wh_summary = wh_summary.merge(issue_summary, on="warehouse_id", how="left")
            for column in ("goods_issue_records", "consumption_value"):
                if column not in wh_summary.columns:
                    wh_summary[column] = 0
                wh_summary[column] = wh_summary[column].fillna(0)
        st.dataframe(wh_summary, width="stretch", hide_index=True)

        st.divider()
        st.subheader("Supplier Performance — Overall")
        st.caption("Supplier performance is global: the supplier scorecard view does not contain warehouse or material dimensions. Filters above do not affect this section.")
        if suppliers.empty:
            st.info("No supplier activity found.")
        else:
            currencies = suppliers["currency"].dropna().unique().tolist()
            if len(currencies) == 1:
                total_ordered = suppliers["ordered_value"].sum()
                total_received = suppliers["received_value_at_po_price"].sum()
                fulfillment = 100 * total_received / total_ordered if total_ordered else None
                st.metric("Value-weighted Fulfillment", f"{fulfillment:.2f}%" if fulfillment is not None else "N/A")
            else:
                st.warning("Multiple currencies: no overall monetary fulfillment rate without currency conversion.")
            completed = suppliers["completed_lines_with_delivery_result"].sum()
            on_time = suppliers["on_time_completed_lines"].sum()
            st.metric("On-time Completed PO Lines", f"{int(on_time)} / {int(completed)}")
            st.caption("On-time delivery excludes PO lines that are not yet fully received.")
            st.dataframe(suppliers, width="stretch", hide_index=True)
            st.bar_chart(suppliers.set_index("supplier_name")["fulfillment_pct_value_weighted"].apply(pd.to_numeric, errors="coerce"))

        st.divider()
        st.subheader("Open Purchase Orders — Action List")
        if open_po_f.empty:
            st.success("No open PO lines match the selected filters.")
        else:
            st.dataframe(open_po_f.sort_values("outstanding_value", ascending=False), width="stretch", hide_index=True)

        st.download_button(
            "Download Executive KPI Summary (CSV)",
            data=pd.DataFrame([{
                "warehouse_filter": warehouse_filter,
                "material_filter": material_filter,
                "purchase_orders": int(po_f["po_number"].nunique()),
                "po_value_usd": float(po_f["po_line_value"].sum()),
                "outstanding_value_usd": float(open_po_f["outstanding_value"].sum()),
                "open_po_lines": len(open_po_f),
                "inventory_value_usd": float(inventory_f["stock_value"].sum()),
                "materials_in_stock": int(inventory_f.loc[inventory_f["stock_quantity"] > 0, "material_id"].nunique()),
                "active_warehouses": int(inventory_f.loc[inventory_f["stock_quantity"] > 0, "warehouse_id"].nunique()),
                "low_stock_demo": int((inventory_f["stock_status"] == "Low Stock").sum()),
                "goods_receipts": len(receipts_f),
                "goods_issues": len(issues_f),
                "transfer_legs": len(transfers_f),
                "consumption_value_usd": float(consumption_f["consumption_value"].sum()),
            }]).to_csv(index=False).encode("utf-8-sig"),
            file_name="GLSS_Executive_KPIs.csv",
            mime="text/csv",
        )

    except Exception as error:
        st.error("Could not load Executive Dashboard from the Data Warehouse. Check ETL refresh and SQL views.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)


elif module == "Master Data":
    from master_data import render_master_data
    try:
        render_master_data(role)
    except Exception as error:
        logging.getLogger("glss").error("Master Data unavailable: %s", type(error).__name__)
        st.error("Could not load Master Data. Please try again later.")

elif module == "Purchase Orders" and role == "Management":
    st.subheader("Purchase Orders — Read-only")
    try:
        po_data = load_purchase_orders()
        if po_data.empty:
            st.info("No Purchase Orders found.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Purchase Orders", po_data["po_number"].nunique())
            c2.metric("Total PO Items", len(po_data))
            c3.metric("Total PO Value (USD)", f"${po_data['line_total'].sum():,.2f}")
            st.dataframe(po_data, width="stretch", hide_index=True)
    except Exception as error:
        st.error("Could not load Purchase Orders.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)

elif module == "Purchase Orders":
    st.subheader("Purchase Order Management")
    try:
        po_data = load_purchase_orders()
        if po_data.empty:
            st.warning("No Purchase Orders found.")
        else:
            col1, col2, col3 = st.columns(3)
            col1.metric("Total Purchase Orders", po_data["po_number"].nunique())
            col2.metric("Total PO Items", len(po_data))
            col3.metric("Total PO Value (USD)", f"${po_data['line_total'].sum():,.2f}")
            st.subheader("Purchase Order Details")
            st.dataframe(po_data, width="stretch", hide_index=True)

        st.divider()
        st.subheader("Create New Purchase Order")

        suppliers = load_suppliers()
        materials = load_materials()
        warehouses = load_warehouses()

        supplier_options = dict(zip(suppliers["supplier_id"], suppliers["supplier_name"]))
        material_options = dict(zip(materials["material_id"], materials["material_description"]))
        warehouse_options = dict(zip(warehouses["warehouse_id"], warehouses["warehouse_name"]))

        if not supplier_options or not material_options or not warehouse_options:
            st.error("Supplier, material or warehouse master data is missing.")
            st.stop()

        material_labels = {f"{key} - {value}": key for key, value in material_options.items()}
        warehouse_labels = {f"{key} - {value}": key for key, value in warehouse_options.items()}

        if "po_editor_version" not in st.session_state:
            st.session_state.po_editor_version = 0
        if "po_items" not in st.session_state:
            st.session_state.po_items = blank_po_items()

        editor_key = f"multi_po_editor_{st.session_state.po_editor_version}"

        st.markdown("#### Purchase Order Header")
        selected_supplier = st.selectbox(
            "Supplier",
            options=list(supplier_options.keys()),
            format_func=lambda key: f"{key} - {supplier_options[key]}",
        )
        expected_delivery_date = st.date_input(
            "Expected Delivery Date",
            value=date.today() + timedelta(days=7),
            min_value=date.today(),
        )
        st.caption("The PO number is generated automatically when you save.")

        st.markdown("#### Purchase Order Items")
        st.info("Add materials in separate rows using the + control. You can also delete rows.")
        edited_items = st.data_editor(
            st.session_state.po_items,
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                "Material": st.column_config.SelectboxColumn(
                    "Material", options=list(material_labels.keys()), required=True,
                ),
                "Warehouse": st.column_config.SelectboxColumn(
                    "Warehouse", options=list(warehouse_labels.keys()), required=True,
                ),
                "Quantity": st.column_config.NumberColumn(
                    "Quantity", min_value=0.01, step=1.0, required=True,
                ),
                "Unit Price": st.column_config.NumberColumn(
                    "Unit Price (USD)", min_value=0.01, step=0.5,
                    format="%.2f", required=True,
                ),
            },
            key=editor_key,
        )

        valid_items = []
        total_value = Decimal("0")
        validation_error = None

        for row_number, (_, item) in enumerate(edited_items.iterrows(), start=1):
            material_label = item["Material"]
            warehouse_label = item["Warehouse"]

            if (
                pd.isna(material_label)
                or pd.isna(warehouse_label)
                or not material_label
                or not warehouse_label
                or material_label not in material_labels
                or warehouse_label not in warehouse_labels
            ):
                validation_error = f"Row {row_number}: Please select a material and warehouse."
                break

            try:
                quantity = Decimal(str(item["Quantity"]))
                unit_price = Decimal(str(item["Unit Price"]))
            except (InvalidOperation, ValueError, TypeError):
                validation_error = f"Row {row_number}: Invalid quantity or unit price."
                break

            if (
                not quantity.is_finite() or not unit_price.is_finite()
                or quantity <= 0 or unit_price <= 0
            ):
                validation_error = f"Row {row_number}: Quantity and price must be positive."
                break

            valid_items.append({
                "material_id": material_labels[material_label],
                "warehouse_id": warehouse_labels[warehouse_label],
                "quantity": quantity,
                "unit_price": unit_price,
            })
            total_value += quantity * unit_price

        if validation_error:
            st.warning(validation_error)
        if edited_items.empty:
            st.warning("Add at least one item to create a Purchase Order.")

        st.metric("Total Purchase Order Value (USD)", f"${total_value:,.2f}")

        if st.button(
            "💾 Save Purchase Order",
            type="primary",
            disabled=validation_error is not None or not valid_items,
        ):
            try:
                new_po_number = create_purchase_order_multi(
                    supplier_id=selected_supplier,
                    items=valid_items,
                    expected_delivery_date=expected_delivery_date,
                )
            except Exception as save_error:
                st.error("Failed to save Purchase Order.")
                logging.getLogger("glss").error("GLSS operation failed: %s", type(save_error).__name__)
            else:
                st.session_state.po_save_confirmation = (
                    f"Purchase Order {new_po_number} created successfully "
                    f"with {len(valid_items)} item(s)!"
                )
                st.session_state.po_items = blank_po_items()
                st.session_state.po_editor_version += 1
                st.rerun()

        if "po_save_confirmation" in st.session_state:
            st.success(st.session_state.pop("po_save_confirmation"))

    except Exception as error:
        st.error("Could not load Purchase Orders.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)

elif module == "Goods Receipts (101)":
    st.subheader("Receive Materials Against Purchase Orders")
    st.caption("Movement 101 increases stock in the warehouse assigned to the PO item.")

    if "gr_save_confirmation" in st.session_state:
        st.success(st.session_state.pop("gr_save_confirmation"))

    try:
        outstanding = load_open_po_items()

        if outstanding.empty:
            st.info("No outstanding Purchase Order items are available to receive.")
        else:
            po_options = outstanding["po_number"].drop_duplicates().tolist()
            selected_po = st.selectbox("Purchase Order", options=po_options, key="gr_po_select")
            po_lines = outstanding[outstanding["po_number"] == selected_po].copy()

            supplier_name = po_lines.iloc[0]["supplier_name"]
            st.write(f"**Supplier:** {supplier_name}")

            display_columns = [
                "item_number", "material_id", "material_description", "warehouse_id",
                "ordered_quantity", "received_quantity", "remaining_quantity",
            ]
            st.dataframe(po_lines[display_columns], width="stretch", hide_index=True)

            st.markdown("#### Post Goods Receipt")
            item_numbers = po_lines["item_number"].tolist()
            selected_item = st.selectbox(
                "Purchase Order Item",
                options=item_numbers,
                format_func=lambda n: (
                    f"Item {n} — "
                    f"{po_lines.loc[po_lines['item_number'] == n, 'material_description'].iloc[0]}"
                ),
                key="gr_item_select",
            )
            selected_row = po_lines.loc[po_lines["item_number"] == selected_item].iloc[0]
            remaining = Decimal(str(selected_row["remaining_quantity"]))
            st.write(f"**Material:** {selected_row['material_id']} — {selected_row['material_description']}")
            st.write(f"**Receiving Warehouse:** {selected_row['warehouse_id']}")
            st.metric("Quantity Remaining", f"{remaining:g}")

            # A text field preserves decimal precision and allows validation before saving.
            quantity_text = st.text_input(
                "Quantity to Receive",
                value="1",
                key=f"gr_quantity_{selected_po}_{selected_item}",
                help="Enter a positive quantity no greater than the remaining PO quantity.",
            )
            quantity_error = None
            try:
                receipt_qty = Decimal(quantity_text.strip())
                if not receipt_qty.is_finite() or receipt_qty <= 0:
                    quantity_error = "Enter a positive, finite quantity."
                elif receipt_qty > remaining:
                    quantity_error = f"Cannot receive more than {remaining:g} outstanding units."
            except (InvalidOperation, ValueError):
                receipt_qty = None
                quantity_error = "Enter a valid numeric quantity."

            if quantity_error:
                st.warning(quantity_error)

            if st.button(
                "📥 Post Goods Receipt (101)",
                type="primary",
                disabled=quantity_error is not None,
            ):
                try:
                    gr_id, movement_id = create_goods_receipt(
                        po_number=selected_po,
                        item_number=int(selected_item),
                        received_quantity=receipt_qty,
                    )
                except Exception as save_error:
                    st.error("Failed to confirm Goods Receipt. Check the transaction history before retrying.")
                    logging.getLogger("glss").error("GLSS operation failed: %s", type(save_error).__name__)
                else:
                    st.session_state.gr_save_confirmation = (
                        f"Goods Receipt {gr_id} posted successfully. "
                        f"Inventory movement {movement_id} recorded for "
                        f"{receipt_qty:g} unit(s) of {selected_row['material_id']} "
                        f"in {selected_row['warehouse_id']}."
                    )
                    st.rerun()

    except Exception as error:
        st.error("Could not load outstanding Purchase Order items.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)

    # Goods Receipt History
    st.divider()
    st.subheader("Goods Receipt History")

    try:
        gr_history = load_goods_receipt_history()

        if gr_history.empty:
            st.info("No Goods Receipts recorded yet.")
        else:
            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total Goods Receipts",
                gr_history["gr_id"].nunique()
            )

            col2.metric(
                "Total Quantity Received",
                f"{gr_history['received_quantity'].sum():,.2f}"
            )

            col3.metric(
                "Total Received Value (USD)",
                f"${gr_history['received_value'].sum():,.2f}"
            )

            st.dataframe(
                gr_history,
                width="stretch",
                hide_index=True
            )

    except Exception as error:
        st.error("Could not load Goods Receipt History.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)



elif module == "Goods Issues (201)":

    st.subheader("Goods Issues — Movement 201")
    st.caption(
        "Issue materials from warehouse inventory "
        "for operational consumption."
    )

    try:
        stock_data = load_available_stock()

        if stock_data.empty:
            st.warning(
                "No available stock found in the warehouses."
            )

        else:
            st.subheader("Available Warehouse Stock")

            st.dataframe(
                stock_data,
                width="stretch",
                hide_index=True
            )

            st.divider()
            st.subheader("Post Goods Issue")

            # Select a material and warehouse combination.
            stock_options = {}

            for _, row in stock_data.iterrows():

                label = (
                    f"{row['material_id']} - "
                    f"{row['material_description']} | "
                    f"{row['warehouse_id']} - "
                    f"{row['warehouse_name']}"
                )

                stock_options[label] = row

            selected_stock = st.selectbox(
                "Material / Warehouse",
                options=list(stock_options.keys())
            )

            selected_row = stock_options[selected_stock]

            material_id = selected_row["material_id"]
            warehouse_id = selected_row["warehouse_id"]

            available_quantity = float(
                selected_row["available_quantity"]
            )

            st.markdown(
                f"**Material:** {material_id} — "
                f"{selected_row['material_description']}"
            )

            st.markdown(
                f"**Warehouse:** {warehouse_id} — "
                f"{selected_row['warehouse_name']}"
            )

            st.metric(
                "Available Stock",
                f"{available_quantity:,.2f} "
                f"{selected_row['unit_of_measure']}"
            )

            issue_quantity = st.number_input(
                "Quantity to Issue",
                min_value=0.01,
                max_value=available_quantity,
                value=min(1.0, available_quantity),
                step=1.0,
                format="%.2f"
            )

            remaining_after_issue = (
                available_quantity - issue_quantity
            )

            st.metric(
                "Projected Stock After Next Issue",
                f"{remaining_after_issue:,.2f} "
                f"{selected_row['unit_of_measure']}"
            )

            if st.button(
                "📤 Post Goods Issue (201)",
                type="primary"
            ):

                try:
                    gi_number, movement_id = (
                        create_goods_issue(
                            material_id=material_id,
                            warehouse_id=warehouse_id,
                            issue_quantity=issue_quantity
                        )
                    )

                except Exception as save_error:
                    st.error("Failed to post Goods Issue.")
                    logging.getLogger("glss").error("GLSS operation failed: %s", type(save_error).__name__)

                else:
                    st.session_state.gi_confirmation = (
                        f"Goods Issue {gi_number} posted "
                        f"successfully! "
                        f"Stock Movement: {movement_id}"
                    )

                    st.rerun()

            if "gi_confirmation" in st.session_state:
                st.success(
                    st.session_state.pop("gi_confirmation")
                )

    except Exception as error:
        st.error("Could not load Goods Issues.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)


    # ========================================================
    # GOODS ISSUE HISTORY
    # ========================================================

    st.divider()
    st.subheader("Goods Issue History")

    try:
        gi_history = load_goods_issue_history()

        if gi_history.empty:
            st.info("No Goods Issues recorded yet.")

        else:
            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total Goods Issues",
                gi_history["gi_number"].nunique()
            )

            col2.metric(
                "Total Issue Transactions",
                len(gi_history)
            )

            col3.metric(
                "Materials Issued",
                gi_history["material_id"].nunique()
            )

            st.dataframe(
                gi_history,
                width="stretch",
                hide_index=True
            )

    except Exception as error:
        st.error("Could not load Goods Issue History.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)


elif module == "Stock Transfers (311)":

    st.subheader("Stock Transfers — Movement 311")
    st.caption("Transfer materials between warehouses.")

    try:
        stock_data = load_available_stock()
        warehouses = load_warehouses()

        if stock_data.empty:
            st.warning("No available stock to transfer.")

        else:
            st.subheader("Available Stock")
            st.dataframe(
                stock_data, width="stretch", hide_index=True
            )

            st.divider()
            st.subheader("Create Stock Transfer")

            stock_options = {
                f"{row['material_id']} - "
                f"{row['material_description']} | "
                f"{row['warehouse_id']}": row
                for _, row in stock_data.iterrows()
            }

            selected = st.selectbox(
                "Material / Source Warehouse",
                list(stock_options.keys())
            )

            selected_row = stock_options[selected]

            source = selected_row["warehouse_id"]
            material = selected_row["material_id"]
            available = float(
                selected_row["available_quantity"]
            )

            warehouse_names = dict(zip(
                warehouses["warehouse_id"],
                warehouses["warehouse_name"]
            ))

            destinations = [
                wh for wh in warehouse_names
                if wh != source
            ]

            destination = st.selectbox(
                "Destination Warehouse",
                destinations,
                format_func=lambda wh: (
                    f"{wh} - {warehouse_names[wh]}"
                )
            )

            st.metric(
                "Available at Source",
                f"{available:,.2f} "
                f"{selected_row['unit_of_measure']}"
            )

            quantity = st.number_input(
                "Transfer Quantity",
                min_value=0.01,
                max_value=available,
                value=min(1.0, available),
                step=1.0,
                format="%.2f"
            )

            st.metric(
                "Projected Source Stock",
                f"{available - quantity:,.2f} "
                f"{selected_row['unit_of_measure']}"
            )

            if st.button(
                "Transfer Stock (311)",
                type="primary"
            ):
                try:
                    transfer_number = create_stock_transfer(
                        material_id=material,
                        source_warehouse=source,
                        destination_warehouse=destination,
                        transfer_quantity=quantity
                    )

                    st.session_state.transfer_confirmation = (
                        f"Stock Transfer {transfer_number} "
                        f"posted successfully!"
                    )
                    st.rerun()

                except Exception as error:
                    st.error("Stock Transfer failed.")
                    logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)

            if "transfer_confirmation" in st.session_state:
                st.success(
                    st.session_state.pop(
                        "transfer_confirmation"
                    )
                )

    except Exception as error:
        st.error("Could not load Stock Transfers.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)

    st.divider()
    st.subheader("Stock Transfer History")

    try:
        transfer_history = load_stock_transfer_history()

        if transfer_history.empty:
            st.info("No Stock Transfers found.")
        else:
            st.metric(
                "Total Stock Transfers",
                transfer_history["transfer_number"].nunique()
            )
            st.dataframe(
                transfer_history,
                width="stretch",
                hide_index=True
            )

    except Exception as error:
        st.error("Could not load Transfer History.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)



elif module == "Inventory Overview":

    st.subheader("Warehouse Inventory Overview")
    st.caption(
        "Inventory calculated from movements 101, 201 and 311."
    )

    try:
        inventory = load_inventory_overview()

        if inventory.empty:
            st.warning("No inventory records found.")

        else:
            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Materials in Stock",
                inventory.loc[
                    inventory["stock_quantity"] > 0,
                    "material_id"
                ].nunique()
            )

            col2.metric(
                "Warehouses with Stock",
                inventory.loc[
                    inventory["stock_quantity"] > 0,
                    "warehouse_id"
                ].nunique()
            )

            col3.metric(
                "Total Stock Value (USD)",
                f"${inventory['stock_value'].sum():,.2f}"
            )

            st.divider()

            warehouse_options = {
                "All Warehouses": "ALL"
            }

            warehouse_options.update({
                f"{row['warehouse_id']} - "
                f"{row['warehouse_name']}":
                row["warehouse_id"]
                for _, row in inventory[
                    ["warehouse_id", "warehouse_name"]
                ].drop_duplicates().iterrows()
            })

            selected_warehouse = st.selectbox(
                "Filter by Warehouse",
                list(warehouse_options.keys())
            )

            filtered = inventory.copy()

            if warehouse_options[selected_warehouse] != "ALL":
                filtered = filtered[
                    filtered["warehouse_id"]
                    == warehouse_options[selected_warehouse]
                ]

            st.subheader("Inventory Details")
            st.dataframe(
                filtered,
                width="stretch",
                hide_index=True
            )

            st.divider()
            st.subheader("Stock Value by Warehouse")

            warehouse_summary = (
                inventory.groupby(
                    "warehouse_name", as_index=False
                )["stock_value"].sum()
            )

            st.bar_chart(
                warehouse_summary.set_index(
                    "warehouse_name"
                )
            )

            st.caption(
                "Quantities are shown by material and unit "
                "of measure. Stock values use standard prices."
            )

    except Exception as error:
        st.error("Could not load Inventory Overview.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)



elif module == "Transaction History":

    st.subheader("Warehouse Transaction History")
    st.caption(
        "Complete movement ledger for Goods Receipts (101), "
        "Goods Issues (201), and Stock Transfers (311)."
    )

    try:
        history = load_transaction_history()

        if history.empty:
            st.info("No stock movements found.")

        else:
            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total Movement Records",
                len(history)
            )

            col2.metric(
                "Goods Receipts (101)",
                (history["movement_type"] == "101").sum()
            )

            col3.metric(
                "Goods Issues (201)",
                (history["movement_type"] == "201").sum()
            )

            st.divider()
            st.subheader("Filter Transactions")

            f1, f2, f3 = st.columns(3)

            with f1:
                selected_type = st.selectbox(
                    "Movement Type",
                    ["All"] + sorted(
                        history["movement_type"].unique().tolist()
                    )
                )

            with f2:
                selected_warehouse = st.selectbox(
                    "Warehouse",
                    ["All"] + sorted(
                        history["warehouse_id"].unique().tolist()
                    )
                )

            with f3:
                selected_material = st.selectbox(
                    "Material",
                    ["All"] + sorted(
                        history["material_id"].unique().tolist()
                    )
                )

            filtered = history.copy()

            if selected_type != "All":
                filtered = filtered[
                    filtered["movement_type"] == selected_type
                ]

            if selected_warehouse != "All":
                filtered = filtered[
                    filtered["warehouse_id"] == selected_warehouse
                ]

            if selected_material != "All":
                filtered = filtered[
                    filtered["material_id"] == selected_material
                ]

            st.metric(
                "Matching Movement Records",
                len(filtered)
            )

            st.dataframe(
                filtered,
                width="stretch",
                hide_index=True
            )

            st.download_button(
                "Download Transaction History (CSV)",
                data=filtered.to_csv(index=False).encode("utf-8"),
                file_name="GLSS_Transaction_History.csv",
                mime="text/csv"
            )

    except Exception as error:
        st.error("Could not load Transaction History.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)


elif module == "Reports & Analytics":
    st.subheader("Data Warehouse Reports & Analytics")
    st.caption("Reports use the latest completed ETL refresh. New operational transactions appear after an authorized ETL refresh.")

    def load_dw_report(view_name):
        # Fixed allowlist: never interpolate user-supplied SQL identifiers.
        allowed_views = {
            "open_pos": "dw.vw_open_purchase_orders",
            "stock": "dw.vw_stock_on_hand",
            "all_pos": "dw.vw_all_purchase_orders",
            "goods_receipts": "dw.vw_goods_receipts_analysis",
            "goods_issues": "dw.vw_goods_issues_analysis",
            "stock_transfers": "dw.vw_stock_transfers_analysis",
            "movement_history": "dw.vw_complete_movement_history",
            "supplier_performance": "dw.vw_supplier_performance",
            "advanced_inventory": "dw.vw_advanced_inventory_analytics",
            "inventory_consumption": "dw.vw_inventory_consumption_analytics",
            "warehouse_performance": "dw.vw_warehouse_performance",
        }
        if view_name not in allowed_views:
            raise ValueError("Unknown reporting view")
        engine = get_engine()
        with engine.connect() as connection:
            return pd.read_sql_query(text(f"SELECT * FROM {allowed_views[view_name]}"), connection)

    def report_downloads(data, report_name):
        col_csv, col_xlsx = st.columns(2)
        with col_csv:
            st.download_button(
                "Download filtered CSV",
                data=data.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"GLSS_{report_name}.csv",
                mime="text/csv",
                key=f"csv_{report_name}",
            )
        with col_xlsx:
            try:
                buffer = BytesIO()
                with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
                    data.to_excel(writer, index=False, sheet_name="GLSS Report")
                st.download_button(
                    "Download filtered Excel",
                    data=buffer.getvalue(),
                    file_name=f"GLSS_{report_name}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"xlsx_{report_name}",
                )
            except ImportError:
                st.caption("Excel export is temporarily unavailable. CSV export remains available.")

    report_type = st.radio(
        "Select report",
        ["Open Purchase Orders", "Stock on Hand", "All Purchase Orders", "Goods Receipts Analysis",
         "Goods Issues Analysis", "Stock Transfers Analysis", "Complete Movement History",
         "Supplier Performance", "Advanced Inventory Analytics"],
        horizontal=True,
        key="dw_report_type",
    )

    try:
        if report_type == "Open Purchase Orders":
            report = load_dw_report("open_pos")
            st.caption("Outstanding quantities = ordered quantity minus received quantity, per PO line.")
            if report.empty:
                st.success("No open Purchase Order lines found in the last refreshed warehouse data.")
            else:
                report["order_date"] = pd.to_datetime(report["order_date"], errors="coerce")
                report["expected_delivery_date"] = pd.to_datetime(report["expected_delivery_date"], errors="coerce")
                for column in ["outstanding_quantity", "outstanding_value", "ordered_quantity", "received_quantity"]:
                    report[column] = pd.to_numeric(report[column], errors="coerce")

                f1, f2, f3 = st.columns(3)
                with f1:
                    supplier = st.selectbox("Supplier", ["All"] + sorted(report["supplier_name"].dropna().unique().tolist()), key="dw_po_supplier")
                with f2:
                    warehouse = st.selectbox("Warehouse", ["All"] + sorted(report["warehouse_name"].dropna().unique().tolist()), key="dw_po_warehouse")
                with f3:
                    material = st.selectbox("Material", ["All"] + sorted(report["material_description"].dropna().unique().tolist()), key="dw_po_material")

                search = st.text_input("Search PO number or material", key="dw_po_search").strip()
                use_dates = st.checkbox("Filter by order date", key="dw_po_date_enabled")
                date_range = None
                if use_dates:
                    available_dates = report["order_date"].dropna()
                    if not available_dates.empty:
                        date_range = st.date_input(
                            "Order date range",
                            value=(available_dates.min().date(), available_dates.max().date()),
                            key="dw_po_dates",
                        )

                filtered = report.copy()
                if supplier != "All":
                    filtered = filtered[filtered["supplier_name"] == supplier]
                if warehouse != "All":
                    filtered = filtered[filtered["warehouse_name"] == warehouse]
                if material != "All":
                    filtered = filtered[filtered["material_description"] == material]
                if search:
                    mask = (
                        filtered["po_number"].astype(str).str.contains(search, case=False, regex=False, na=False)
                        | filtered["material_description"].astype(str).str.contains(search, case=False, regex=False, na=False)
                    )
                    filtered = filtered[mask]
                if use_dates and isinstance(date_range, (tuple, list)) and len(date_range) == 2:
                    start_date, end_date = date_range
                    filtered = filtered[
                        (filtered["order_date"].dt.date >= start_date)
                        & (filtered["order_date"].dt.date <= end_date)
                    ]

                c1, c2, c3 = st.columns(3)
                c1.metric("Open PO Lines", len(filtered))
                c2.metric("Open PO Documents", filtered["po_number"].nunique())
                c3.metric("Outstanding Value (USD)", f"${filtered['outstanding_value'].sum():,.2f}")
                st.caption("Quantities are kept at material-line level because units of measure can differ.")
                st.dataframe(
                    filtered.sort_values(["order_date", "po_number", "item_number"], ascending=[False, True, True]),
                    width="stretch", hide_index=True,
                )
                report_downloads(filtered, "Open_Purchase_Orders")

        elif report_type == "Stock on Hand":
            report = load_dw_report("stock")
            st.caption("Stock on hand is the sum of signed 101, 201 and 311 movements by material and warehouse.")
            if report.empty:
                st.info("No nonzero stock balances found in the last refreshed warehouse data.")
            else:
                report["stock_on_hand"] = pd.to_numeric(report["stock_on_hand"], errors="coerce")
                f1, f2 = st.columns(2)
                with f1:
                    warehouse = st.selectbox("Warehouse", ["All"] + sorted(report["warehouse_name"].dropna().unique().tolist()), key="dw_stock_warehouse")
                with f2:
                    material = st.selectbox("Material", ["All"] + sorted(report["material_description"].dropna().unique().tolist()), key="dw_stock_material")
                search = st.text_input("Search material code or description", key="dw_stock_search").strip()

                filtered = report.copy()
                if warehouse != "All":
                    filtered = filtered[filtered["warehouse_name"] == warehouse]
                if material != "All":
                    filtered = filtered[filtered["material_description"] == material]
                if search:
                    mask = (
                        filtered["material_id"].astype(str).str.contains(search, case=False, regex=False, na=False)
                        | filtered["material_description"].astype(str).str.contains(search, case=False, regex=False, na=False)
                    )
                    filtered = filtered[mask]

                c1, c2, c3 = st.columns(3)
                c1.metric("Material–Warehouse Balances", len(filtered))
                c2.metric("Distinct Materials", filtered["material_id"].nunique())
                c3.metric("Warehouses", filtered["warehouse_id"].nunique())
                st.dataframe(
                    filtered.sort_values(["warehouse_name", "material_description"]),
                    width="stretch", hide_index=True,
                )
                if not filtered.empty:
                    st.subheader("Materials by Warehouse")
                    st.bar_chart(filtered.groupby("warehouse_name")["material_id"].nunique())
                st.caption("Stock quantities are not summed across different materials or units of measure.")
                report_downloads(filtered, "Stock_on_Hand")


        elif report_type in ("All Purchase Orders", "Goods Receipts Analysis"):
            is_po = report_type == "All Purchase Orders"
            report_key = "all_pos" if is_po else "goods_receipts"
            report = load_dw_report(report_key)
            if report.empty:
                st.info("No matching records in the last refreshed Data Warehouse.")
            else:
                date_column = "order_date" if is_po else "receipt_date"
                report[date_column] = pd.to_datetime(report[date_column], errors="coerce")
                if is_po:
                    report["expected_delivery_date"] = pd.to_datetime(
                        report["expected_delivery_date"], errors="coerce"
                    )
                    numeric_columns = ["ordered_quantity", "received_quantity", "outstanding_quantity",
                                       "unit_price", "po_line_value", "outstanding_value"]
                else:
                    numeric_columns = ["received_quantity", "unit_price", "received_value"]
                for col in numeric_columns:
                    report[col] = pd.to_numeric(report[col], errors="coerce")

                f1, f2, f3 = st.columns(3)
                with f1:
                    supplier = st.selectbox(
                        "Supplier", ["All"] + sorted(report["supplier_name"].dropna().unique().tolist()),
                        key=f"{report_key}_supplier"
                    )
                with f2:
                    warehouse = st.selectbox(
                        "Warehouse", ["All"] + sorted(report["warehouse_name"].dropna().unique().tolist()),
                        key=f"{report_key}_warehouse"
                    )
                with f3:
                    material = st.selectbox(
                        "Material", ["All"] + sorted(report["material_description"].dropna().unique().tolist()),
                        key=f"{report_key}_material"
                    )
                if is_po:
                    status = st.selectbox(
                        "Fulfillment status",
                        ["All"] + sorted(report["fulfillment_status"].dropna().unique().tolist()),
                        key="all_pos_fulfillment"
                    )
                else:
                    status = "All"

                search_label = "Search PO number or material" if is_po else "Search GR ID, PO number or material"
                search = st.text_input(search_label, key=f"{report_key}_search").strip()
                available_dates = report[date_column].dropna()
                date_enabled = st.checkbox("Filter by date range", key=f"{report_key}_date_enabled")
                dates = None
                if date_enabled and not available_dates.empty:
                    dates = st.date_input(
                        "Date range", value=(available_dates.min().date(), available_dates.max().date()),
                        key=f"{report_key}_dates"
                    )

                filtered = report.copy()
                if supplier != "All":
                    filtered = filtered[filtered["supplier_name"] == supplier]
                if warehouse != "All":
                    filtered = filtered[filtered["warehouse_name"] == warehouse]
                if material != "All":
                    filtered = filtered[filtered["material_description"] == material]
                if is_po and status != "All":
                    filtered = filtered[filtered["fulfillment_status"] == status]
                if search:
                    searchable = ["po_number", "material_id", "material_description"]
                    if not is_po:
                        searchable.append("gr_id")
                    mask = pd.Series(False, index=filtered.index)
                    for col in searchable:
                        mask = mask | filtered[col].astype(str).str.contains(
                            search, case=False, regex=False, na=False
                        )
                    filtered = filtered[mask]
                if date_enabled and isinstance(dates, (tuple, list)) and len(dates) == 2:
                    filtered = filtered[
                        (filtered[date_column].dt.date >= dates[0])
                        & (filtered[date_column].dt.date <= dates[1])
                    ]

                c1, c2, c3 = st.columns(3)
                if is_po:
                    c1.metric("PO Documents", filtered["po_number"].nunique())
                    c2.metric("PO Lines", len(filtered))
                    c3.metric("Ordered Value (USD)", f"${filtered['po_line_value'].sum():,.2f}")
                    st.metric("Outstanding Value (USD)", f"${filtered['outstanding_value'].sum():,.2f}")
                    st.caption("Fulfillment status is calculated from received quantities, not the PO header status.")
                else:
                    c1.metric("Goods Receipt Records", filtered["gr_id"].nunique())
                    c2.metric("Related PO Documents", filtered["po_number"].nunique())
                    c3.metric("Received Value (USD)", f"${filtered['received_value'].sum():,.2f}")
                    st.caption("Received quantities should be compared within the same material/unit of measure.")
                st.dataframe(
                    filtered.sort_values(date_column, ascending=False),
                    width="stretch", hide_index=True
                )
                if not filtered.empty:
                    st.subheader("Value by Supplier")
                    value_column = "po_line_value" if is_po else "received_value"
                    by_supplier = filtered.groupby("supplier_name", dropna=False)[value_column].sum()
                    st.bar_chart(by_supplier)
                report_downloads(filtered, "All_Purchase_Orders" if is_po else "Goods_Receipts_Analysis")

        elif report_type == "Advanced Inventory Analytics":
            st.caption(
                "Inventory and consumption figures come from the last completed ETL refresh. "
                "Values are estimated using material standard prices."
            )
            inventory = load_dw_report("advanced_inventory")
            consumption = load_dw_report("inventory_consumption")
            warehouse_perf = load_dw_report("warehouse_performance")

            for column in ("stock_quantity", "stock_value", "standard_price"):
                inventory[column] = pd.to_numeric(inventory[column], errors="coerce").fillna(0)
            for column in ("consumed_quantity", "consumption_value", "unit_price"):
                consumption[column] = pd.to_numeric(consumption[column], errors="coerce").fillna(0)
            consumption["movement_date"] = pd.to_datetime(
                consumption["movement_date"], errors="coerce"
            )
            for column in ("total_stock_value", "consumption_value"):
                warehouse_perf[column] = pd.to_numeric(
                    warehouse_perf[column], errors="coerce"
                ).fillna(0)

            st.info(
                "Low stock currently means 0 < quantity <= 10 in a material–warehouse pair. "
                "This is a DEMONSTRATION threshold, not a material-specific reorder level. "
                "Zero-stock combinations without movement history may be absent from this view."
            )

            f1, f2, f3 = st.columns(3)
            with f1:
                warehouse = st.selectbox(
                    "Warehouse", ["All"] + sorted(inventory["warehouse_name"].dropna().unique().tolist()),
                    key="adv_inv_warehouse",
                )
            with f2:
                material = st.selectbox(
                    "Material", ["All"] + sorted(inventory["material_description"].dropna().unique().tolist()),
                    key="adv_inv_material",
                )
            with f3:
                category = st.selectbox(
                    "Category", ["All"] + sorted(inventory["category"].dropna().unique().tolist()),
                    key="adv_inv_category",
                )
            f4, f5 = st.columns(2)
            with f4:
                status = st.selectbox(
                    "Stock status", ["All", "Available", "Low Stock", "Out of Stock", "Negative Stock"],
                    key="adv_inv_status",
                )
            with f5:
                search = st.text_input(
                    "Search material code or description", key="adv_inv_search"
                ).strip()

            filtered = inventory.copy()
            if warehouse != "All":
                filtered = filtered[filtered["warehouse_name"] == warehouse]
            if material != "All":
                filtered = filtered[filtered["material_description"] == material]
            if category != "All":
                filtered = filtered[filtered["category"] == category]
            if status != "All":
                filtered = filtered[filtered["stock_status"] == status]
            if search:
                filtered = filtered[
                    filtered["material_id"].astype(str).str.contains(search, case=False, regex=False, na=False)
                    | filtered["material_description"].astype(str).str.contains(search, case=False, regex=False, na=False)
                ]

            # Use the material–warehouse pairs in the filtered inventory to scope consumption.
            # This ensures that the same filters drive all charts, KPIs and exports.
            pairs = filtered[["material_id", "warehouse_id"]].drop_duplicates()
            filtered_consumption = consumption.merge(
                pairs, on=["material_id", "warehouse_id"], how="inner"
            )
            if category != "All" and "category" in filtered_consumption.columns:
                filtered_consumption = filtered_consumption[
                    filtered_consumption["category"] == category
                ]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Inventory Value (USD)", f"${filtered['stock_value'].sum():,.2f}")
            c2.metric("Distinct Materials", filtered["material_id"].nunique())
            c3.metric("Warehouses", filtered["warehouse_id"].nunique())
            c4.metric("Low-Stock Pairs (Demo)", int((filtered["stock_status"] == "Low Stock").sum()))
            c5, c6, c7 = st.columns(3)
            c5.metric("Material–Warehouse Records", len(filtered))
            c6.metric("Goods Issue Records (All Dates)", len(filtered_consumption))
            c7.metric("Consumption Value (All Dates, USD)", f"${filtered_consumption['consumption_value'].sum():,.2f}")
            st.caption("Quantities are never summed across different materials or units of measure.")

            st.divider()
            st.subheader("Inventory Detail and Stock Alerts")
            st.dataframe(
                filtered.sort_values(["warehouse_name", "material_description"]),
                width="stretch", hide_index=True,
            )
            report_downloads(filtered, "Advanced_Inventory")
            alerts = filtered[filtered["stock_status"].isin(["Low Stock", "Out of Stock", "Negative Stock"])]
            if alerts.empty:
                st.success("No stock alerts in the current filtered inventory records.")
            else:
                st.warning(f"{len(alerts)} stock alert record(s) in the current selection (demo threshold).")
                st.dataframe(
                    alerts[["material_id", "material_description", "warehouse_name", "unit_of_measure",
                            "stock_quantity", "stock_status"]],
                    width="stretch", hide_index=True,
                )
                report_downloads(alerts, "Advanced_Inventory_Alerts")

            if not filtered.empty:
                st.divider()
                left, right = st.columns(2)
                with left:
                    st.subheader("Stock Value by Warehouse")
                    st.bar_chart(filtered.groupby("warehouse_name")["stock_value"].sum())
                with right:
                    st.subheader("Stock Value by Material")
                    st.bar_chart(filtered.groupby("material_description")["stock_value"].sum())
                st.subheader("Stock Value by Category")
                st.bar_chart(filtered.groupby("category")["stock_value"].sum())

            st.divider()
            st.subheader("Warehouse Performance")
            # Recalculate from filtered inventory and consumption so warehouse metrics
            # remain consistent with the user's filters.
            if filtered.empty:
                st.info("No warehouse performance rows match the current selection.")
            else:
                wh_summary = filtered.groupby(
                    ["warehouse_id", "warehouse_name", "region"], as_index=False
                ).agg(
                    materials_in_stock=("material_id", "nunique"),
                    inventory_records=("material_id", "size"),
                    total_stock_value=("stock_value", "sum"),
                    low_stock_records=("stock_status", lambda x: (x == "Low Stock").sum()),
                )
                if not filtered_consumption.empty:
                    issues = filtered_consumption.groupby("warehouse_id", as_index=False).agg(
                        goods_issue_records=("movement_id", "size"),
                        consumption_value=("consumption_value", "sum"),
                    )
                    wh_summary = wh_summary.merge(issues, on="warehouse_id", how="left")
                else:
                    wh_summary["goods_issue_records"] = 0
                    wh_summary["consumption_value"] = 0.0
                wh_summary[["goods_issue_records", "consumption_value"]] = wh_summary[
                    ["goods_issue_records", "consumption_value"]
                ].fillna(0)
                st.dataframe(
                    wh_summary.sort_values("total_stock_value", ascending=False),
                    width="stretch", hide_index=True,
                )
                report_downloads(wh_summary, "Advanced_Inventory_Warehouses")
                st.caption(
                    "Warehouse comparison above is recalculated for your selected filters. "
                    "The validated dw.vw_warehouse_performance view remains available in PostgreSQL."
                )

            st.divider()
            st.subheader("Goods Consumption (Movement 201)")
            if filtered_consumption.empty:
                st.info("No goods issues match the selected inventory filters.")
            else:
                cdate = st.checkbox("Filter consumption by movement date", key="adv_inv_date_enabled")
                if cdate:
                    valid_dates = filtered_consumption["movement_date"].dropna()
                    if not valid_dates.empty:
                        selected_dates = st.date_input(
                            "Consumption date range",
                            value=(valid_dates.min().date(), valid_dates.max().date()),
                            key="adv_inv_dates",
                        )
                        if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
                            filtered_consumption = filtered_consumption[
                                (filtered_consumption["movement_date"].dt.date >= selected_dates[0])
                                & (filtered_consumption["movement_date"].dt.date <= selected_dates[1])
                            ]
                st.metric("Consumption Value in Date Selection (USD)",
                          f"${filtered_consumption['consumption_value'].sum():,.2f}")
                st.dataframe(
                    filtered_consumption.sort_values("movement_date", ascending=False),
                    width="stretch", hide_index=True,
                )
                if not filtered_consumption.empty:
                    st.subheader("Consumption Value by Material")
                    st.bar_chart(filtered_consumption.groupby("material_description")["consumption_value"].sum())
                    st.subheader("Consumption Value by Warehouse")
                    st.bar_chart(filtered_consumption.groupby("warehouse_name")["consumption_value"].sum())
                    st.subheader("Consumption Value by Date")
                    st.bar_chart(filtered_consumption.groupby(
                        filtered_consumption["movement_date"].dt.date
                    )["consumption_value"].sum())
                report_downloads(filtered_consumption, "Advanced_Inventory_Consumption")

        elif report_type == "Supplier Performance":
            report = load_dw_report("supplier_performance")
            st.caption("Supplier scorecard based on the last completed ETL refresh. Only suppliers with PO activity appear.")
            if report.empty:
                st.info("No supplier purchase order activity found in the Data Warehouse.")
            else:
                money_cols = ["ordered_value", "received_value_at_po_price", "outstanding_value",
                              "fulfillment_pct_value_weighted", "on_time_pct_completed_lines"]
                count_cols = ["po_documents", "po_lines", "open_po_lines", "fully_received_lines",
                              "partially_received_lines", "not_received_lines",
                              "completed_lines_with_delivery_result", "on_time_completed_lines",
                              "late_completed_lines"]
                for column in money_cols + count_cols:
                    report[column] = pd.to_numeric(report[column], errors="coerce")

                f1, f2 = st.columns(2)
                with f1:
                    supplier = st.selectbox(
                        "Supplier", ["All"] + sorted(report["supplier_name"].dropna().unique().tolist()),
                        key="dw_supplier_perf_supplier",
                    )
                with f2:
                    currency = st.selectbox(
                        "Currency", ["All"] + sorted(report["currency"].dropna().unique().tolist()),
                        key="dw_supplier_perf_currency",
                    )
                search = st.text_input("Search supplier ID or name", key="dw_supplier_perf_search").strip()

                filtered = report.copy()
                if supplier != "All":
                    filtered = filtered[filtered["supplier_name"] == supplier]
                if currency != "All":
                    filtered = filtered[filtered["currency"] == currency]
                if search:
                    mask = (
                        filtered["supplier_id"].astype(str).str.contains(search, case=False, regex=False, na=False)
                        | filtered["supplier_name"].astype(str).str.contains(search, case=False, regex=False, na=False)
                    )
                    filtered = filtered[mask]

                currencies = filtered["currency"].dropna().unique().tolist()
                single_currency = len(currencies) == 1
                money_unit = currencies[0] if single_currency else "mixed currencies"
                total_ordered = filtered["ordered_value"].sum()
                total_received = filtered["received_value_at_po_price"].sum()
                total_outstanding = filtered["outstanding_value"].sum()
                fulfillment = (100 * total_received / total_ordered) if total_ordered else None
                completed = filtered["completed_lines_with_delivery_result"].sum()
                on_time = filtered["on_time_completed_lines"].sum()
                on_time_rate = (100 * on_time / completed) if completed else None

                if not single_currency and not filtered.empty:
                    st.warning("Multiple currencies selected. Monetary totals and the overall value-weighted fulfillment rate are hidden to avoid combining currencies without FX conversion.")

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Active Suppliers", filtered["supplier_id"].nunique())
                c2.metric("PO Documents", int(filtered["po_documents"].sum()))
                c3.metric("PO Lines", int(filtered["po_lines"].sum()))
                c4.metric("Open PO Lines", int(filtered["open_po_lines"].sum()))

                c5, c6, c7 = st.columns(3)
                if single_currency:
                    c5.metric(f"Ordered Value ({money_unit})", f"{total_ordered:,.2f}")
                    c6.metric(f"Received Value ({money_unit})", f"{total_received:,.2f}")
                    c7.metric(f"Outstanding Value ({money_unit})", f"{total_outstanding:,.2f}")
                else:
                    c5.metric("Ordered Value", "—")
                    c6.metric("Received Value", "—")
                    c7.metric("Outstanding Value", "—")

                c8, c9, c10 = st.columns(3)
                c8.metric("Value-weighted Fulfillment", f"{fulfillment:.2f}%" if single_currency and fulfillment is not None else "N/A")
                c9.metric("On-time Completed Lines", f"{int(on_time)} / {int(completed)}")
                c10.metric("On-time Rate (Completed)", f"{on_time_rate:.2f}%" if on_time_rate is not None else "N/A")
                st.caption("On-time delivery is measured only for fully received PO lines. Outstanding lines are excluded from the on-time denominator.")
                st.caption("Value-weighted fulfillment uses received value at PO prices divided by ordered value, and is aggregated only within one currency.")

                st.subheader("Supplier Performance Scorecard")
                display = filtered.sort_values(["ordered_value", "supplier_name"], ascending=[False, True])
                st.dataframe(display, width="stretch", hide_index=True)

                if not filtered.empty:
                    st.divider()
                    if single_currency:
                        st.subheader("Purchasing Value by Supplier")
                        values = filtered.set_index("supplier_name")[["ordered_value", "received_value_at_po_price", "outstanding_value"]]
                        st.bar_chart(values)
                    st.subheader("Fulfillment by Supplier (%)")
                    st.bar_chart(filtered.set_index("supplier_name")["fulfillment_pct_value_weighted"])
                    st.subheader("PO Line Status by Supplier")
                    st.bar_chart(filtered.set_index("supplier_name")[["fully_received_lines", "partially_received_lines", "not_received_lines"]])
                report_downloads(display, "Supplier_Performance")

        elif report_type in ("Goods Issues Analysis", "Stock Transfers Analysis", "Complete Movement History"):
            report_config = {
                "Goods Issues Analysis": ("goods_issues", "Goods_Issues_Analysis"),
                "Stock Transfers Analysis": ("stock_transfers", "Stock_Transfers_Analysis"),
                "Complete Movement History": ("movement_history", "Complete_Movement_History"),
            }
            report_key, export_name = report_config[report_type]
            report = load_dw_report(report_key)
            st.caption("Data comes from the last completed ETL refresh, not directly from live operational tables.")

            if report.empty:
                st.info("No movement records available in this Data Warehouse report.")
            else:
                report["movement_date"] = pd.to_datetime(report["movement_date"], errors="coerce")
                for numeric_column in ("quantity_change", "issued_quantity", "movement_quantity"):
                    if numeric_column in report.columns:
                        report[numeric_column] = pd.to_numeric(report[numeric_column], errors="coerce")

                f1, f2, f3 = st.columns(3)
                with f1:
                    warehouse = st.selectbox(
                        "Warehouse", ["All"] + sorted(report["warehouse_name"].dropna().unique().tolist()),
                        key=f"{report_key}_warehouse",
                    )
                with f2:
                    material = st.selectbox(
                        "Material", ["All"] + sorted(report["material_description"].dropna().unique().tolist()),
                        key=f"{report_key}_material",
                    )
                with f3:
                    if report_key == "movement_history":
                        movement_type = st.selectbox(
                            "Movement type", ["All"] + sorted(report["movement_type"].dropna().unique().tolist()),
                            key=f"{report_key}_type",
                        )
                    elif report_key == "stock_transfers":
                        movement_direction = st.selectbox(
                            "Transfer direction", ["All", "IN", "OUT"],
                            key=f"{report_key}_direction",
                        )
                    else:
                        st.caption("Movement type: 201 — Goods Issues")

                search = st.text_input(
                    "Search movement ID, document, or material",
                    key=f"{report_key}_search",
                ).strip()
                date_enabled = st.checkbox("Filter by movement date", key=f"{report_key}_date_enabled")
                date_range = None
                valid_dates = report["movement_date"].dropna()
                if date_enabled and not valid_dates.empty:
                    date_range = st.date_input(
                        "Movement date range",
                        value=(valid_dates.min().date(), valid_dates.max().date()),
                        key=f"{report_key}_dates",
                    )

                filtered = report.copy()
                if warehouse != "All":
                    filtered = filtered[filtered["warehouse_name"] == warehouse]
                if material != "All":
                    filtered = filtered[filtered["material_description"] == material]
                if report_key == "movement_history" and movement_type != "All":
                    filtered = filtered[filtered["movement_type"] == movement_type]
                if report_key == "stock_transfers" and movement_direction != "All":
                    filtered = filtered[filtered["movement_direction"] == movement_direction]
                if search:
                    searchable = ["movement_id", "reference_document", "material_id", "material_description"]
                    search_mask = pd.Series(False, index=filtered.index)
                    for column in searchable:
                        if column in filtered.columns:
                            search_mask |= filtered[column].astype(str).str.contains(
                                search, case=False, regex=False, na=False,
                            )
                    filtered = filtered[search_mask]
                if date_enabled and isinstance(date_range, (tuple, list)) and len(date_range) == 2:
                    filtered = filtered[
                        (filtered["movement_date"].dt.date >= date_range[0])
                        & (filtered["movement_date"].dt.date <= date_range[1])
                    ]

                if report_key == "goods_issues":
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Goods Issue Records", len(filtered))
                    c2.metric("Materials Issued", filtered["material_id"].nunique())
                    c3.metric("Issuing Warehouses", filtered["warehouse_id"].nunique())
                    st.caption("Issued quantities are shown per material; different units of measure are not added together.")
                elif report_key == "stock_transfers":
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Transfer Movement Legs", len(filtered))
                    c2.metric("Transfer Documents", filtered["reference_document"].dropna().nunique())
                    c3.metric("Net Quantity Change", f"{filtered['quantity_change'].sum():,.2f}")
                    st.caption(
                        "Each transfer normally has one OUT and one IN leg. Document counts assume "
                        "reference_document uniquely identifies a transfer. Net quantity is meaningful "
                        "only for a balanced selection of comparable materials and units."
                    )
                else:
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Movement Records", len(filtered))
                    c2.metric("Goods Receipts (101)", int((filtered["movement_type"] == "101").sum()))
                    c3.metric("Goods Issues (201)", int((filtered["movement_type"] == "201").sum()))
                    c4.metric("Transfer Legs (311)", int((filtered["movement_type"] == "311").sum()))
                    st.caption("A transfer is represented by two ledger entries; do not treat both legs as separate transfers.")

                st.dataframe(
                    filtered.sort_values(["movement_date", "movement_id"], ascending=[False, True]),
                    width="stretch", hide_index=True,
                )
                if not filtered.empty:
                    st.divider()
                    if report_key == "movement_history":
                        st.subheader("Movement Records by Type")
                        st.bar_chart(filtered.groupby("movement_type").size())
                    elif report_key == "stock_transfers":
                        st.subheader("Transfer Legs by Direction")
                        st.bar_chart(filtered.groupby("movement_direction").size())
                    else:
                        st.subheader("Goods Issue Records by Warehouse")
                        st.bar_chart(filtered.groupby("warehouse_name").size())
                    st.subheader("Movement Records by Date")
                    daily_counts = filtered.groupby(filtered["movement_date"].dt.date).size()
                    st.bar_chart(daily_counts)
                report_downloads(filtered, export_name)

    except Exception as error:
        st.error("Could not load the Data Warehouse report. Check that the ETL and reporting views are available.")
        logging.getLogger("glss").error("GLSS operation failed: %s", type(error).__name__)


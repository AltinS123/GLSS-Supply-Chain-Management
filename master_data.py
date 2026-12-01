"""Master data maintenance using the existing raw schema."""
from decimal import Decimal
import re
import streamlit as st
from sqlalchemy import text
from db import get_engine, load_materials, load_suppliers, load_warehouses
from auth import require_admin, write_audit

CONFIG = {
    'Materials': ('materials', 'material_id', 'MAT', ('material_description','category','unit_of_measure','standard_price'), load_materials),
    'Suppliers': ('suppliers', 'supplier_id', 'SUP', ('supplier_name','country','supplier_category'), load_suppliers),
    'Warehouses': ('warehouses', 'warehouse_id', 'WH', ('warehouse_name','region','warehouse_type'), load_warehouses),
}
LABELS = {'material_description':'Material description','category':'Category','unit_of_measure':'Unit of measure','standard_price':'Standard price (USD)','supplier_name':'Supplier name','country':'Country','supplier_category':'Supplier category','warehouse_name':'Warehouse name','region':'Region','warehouse_type':'Warehouse type'}


def save_master(section, values, record_id=None):
    engine = get_engine()
    identity = require_admin(engine)
    table, key, prefix, fields, _ = CONFIG[section]
    if set(values) != set(fields):
        raise ValueError('Invalid master data fields.')
    clean = {}
    for field in fields:
        if field == 'standard_price':
            price = Decimal(str(values[field]))
            if not price.is_finite() or price <= 0:
                raise ValueError('Standard price must be positive.')
            clean[field] = price
        else:
            value = str(values[field]).strip()
            if not value:
                raise ValueError(f'{LABELS[field]} is required.')
            clean[field] = value.upper() if field == 'unit_of_measure' else value
    with engine.begin() as conn:
        # Serialize master writes, including ID allocation and duplicate checks.
        conn.execute(text(f'LOCK TABLE raw.{table} IN SHARE ROW EXCLUSIVE MODE'))
        if record_id is not None:
            old = conn.execute(text(f'SELECT * FROM raw.{table} WHERE {key} = :id'), {'id':record_id}).mappings().one()
            if section == 'Materials':
                # Preserve historical quantity units and valuation basis.
                if clean['unit_of_measure'] != old['unit_of_measure'] or clean['standard_price'] != old['standard_price']:
                    raise ValueError('Existing material units and standard prices are locked in this demo.')
        name = fields[0]
        duplicate = conn.execute(text(f'SELECT 1 FROM raw.{table} WHERE lower(trim({name})) = lower(:name) AND (CAST(:id AS text) IS NULL OR {key} <> :id)'), {'name':clean[name], 'id':record_id}).first()
        if duplicate:
            raise ValueError('A record with this name already exists.')
        if record_id is None:
            ids = conn.execute(text(f'SELECT {key} FROM raw.{table}')).scalars()
            numbers = [int(m.group(1)) for value in ids if (m := re.fullmatch(prefix+r'(\d+)', str(value), re.I))]
            record_id = f'{prefix}{max(numbers, default=0)+1:03d}'
            cols = (key,) + fields
            conn.execute(text(f"INSERT INTO raw.{table} ({', '.join(cols)}) VALUES ({', '.join(':'+c for c in cols)})"), {**clean,key:record_id})
            action = 'CREATE'
        else:
            conn.execute(text(f"UPDATE raw.{table} SET {', '.join(c+' = :'+c for c in fields)} WHERE {key} = :record_id"), {**clean,'record_id':record_id})
            action = 'UPDATE'
        entity = {'Materials':'MATERIAL','Suppliers':'SUPPLIER','Warehouses':'WAREHOUSE'}[section]
        write_audit(conn, identity['user_id'], f'{action}_{entity}', entity, record_id)
    return record_id


def render_master_data(role):
    if "master_notice" in st.session_state:
        st.success(st.session_state.pop("master_notice"))
    st.caption('Operational master records. Refresh ETL to update analytical reports.')
    section = st.radio('Master data type', list(CONFIG), horizontal=True)
    _, key, _, fields, loader = CONFIG[section]
    try:
        data = loader()
        st.metric(f'Total {section.lower()}', len(data))
        st.dataframe(data, hide_index=True, width='stretch')
        if role != 'Admin':
            return
        mode = st.radio('Action', ['Create','Edit'], horizontal=True, key=f'master_mode_{section}')
        old = {}
        record_id = None
        if mode == 'Edit':
            if data.empty:
                st.info('No records to edit.')
                return
            names = dict(zip(data[key], data[fields[0]]))
            record_id = st.selectbox('Select record', list(names), format_func=lambda x:f'{x} — {names[x]}')
            old = data.loc[data[key] == record_id].iloc[0].to_dict()
        else:
            st.caption('The ID is assigned automatically when saved.')
        with st.form(f'master_{section}_{mode}_{record_id}'):
            values = {}
            for field in fields:
                locked = mode == 'Edit' and field in ('unit_of_measure','standard_price')
                if field == 'standard_price':
                    values[field] = st.number_input(LABELS[field], min_value=0.0, value=float(old.get(field, 0.5)), format='%.4f', disabled=locked)
                    if locked:
                        values[field] = old[field]
                else:
                    values[field] = st.text_input(LABELS[field], value=str(old.get(field, '')), disabled=locked)
                    if locked:
                        values[field] = old[field]
            if mode == 'Edit' and section == 'Materials':
                st.caption('Unit and standard price are locked to protect historical quantities and valuation.')
            submitted = st.form_submit_button(f'{mode} record', type='primary')
        if submitted:
            try:
                saved = save_master(section, values, record_id)
                st.session_state['master_notice'] = f'{saved} saved successfully.'
                st.rerun()
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))
            except Exception:
                st.error('Save failed. Check database constraints and connection. No partial change was committed.')
    except Exception:
        st.error('Could not load master data. Check the database connection.')

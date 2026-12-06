# GLSS | Global Logistics & Supply Solutions

**End-to-end Supply Chain Management & Data Warehouse System**

GLSS is a fictional portfolio project integrating ERP-inspired procurement and warehouse operations, relational database design, Python data engineering, cloud deployment and business intelligence.

**[Live Streamlit application](https://glss-supply-chain.streamlit.app)** · [Source repository](https://github.com/AltinS123/GLSS-Supply-Chain-Management)

The hosted application requires an authorized account. No public login credentials are distributed in this repository.

## Business objectives

- Centralize material, supplier and warehouse master data.
- Manage multi-line purchase orders, partial deliveries and outstanding commitments.
- Record goods receipts, goods issues and inter-warehouse transfers.
- Monitor stock valuation, consumption and supplier performance.
- Transform operational transactions into dimensional datasets for management reporting.

## Technology stack

| Layer | Technology |
|---|---|
| Operational application | Python 3.14, Streamlit |
| Database | PostgreSQL 18, Neon |
| Connectivity | SQLAlchemy, psycopg, TLS |
| Data engineering | Python, SQL, pandas |
| Reporting | Power BI Desktop, Streamlit, Altair |
| Exports | CSV, Excel (openpyxl) |
| Authentication | Argon2, application role-based authorization |
| Hosting | Streamlit Community Cloud |
| Version control | Git, GitHub |

## Architecture

```mermaid
flowchart TD
    U[Admin / Management] --> A[Streamlit Community Cloud]
    subgraph N[Neon PostgreSQL]
        R[raw - operational data]
        S[staging - intermediate data]
        D[dw - facts, dimensions and views]
        L[app - users, roles and audit]
    end
    A -->|glss_app| R
    A -->|glss_app| L
    R -->|Python ETL| S
    S --> D
    D -->|Analytical queries| A
    D -->|glss_bi - read-only import| B[Power BI Desktop]
```

Operational screens read current operational data. Analytical reports use the last successful ETL refresh. ETL is manually triggered using an authorized database account; Power BI imports the refreshed warehouse data. The local and cloud databases are independent environments, not automatically synchronized.

## Application modules

| Module | Admin | Management |
|---|---|---|
| Executive Dashboard | View | View |
| Master Data | Manage | Read-only |
| Purchase Orders | Create and view | Read-only |
| Goods Receipts (101) | Post and view | — |
| Goods Issues (201) | Post and view | — |
| Stock Transfers (311) | Post and view | — |
| Inventory Overview | View | View |
| Transaction History | View | View |
| Reports & Analytics | View and export | View and export |

Movement codes are inspired by ERP inventory workflows. GLSS is not an SAP integration.

## Database design

Four schemas, 24 tables and 14 analytical views:

| Schema | Tables | Purpose |
|---|---:|---|
| raw | 7 | Operational master data, purchase orders, receipts and stock ledger |
| staging | 6 | Intermediate ETL datasets |
| dw | 7 | Dimensional model and analytical views |
| app | 4 | Users, roles, role assignments and audit logs |

### Dimensional model

**Dimensions:** `dim_material`, `dim_supplier`, `dim_warehouse`, `dim_date`.

**Facts:** `fact_purchase_orders`, `fact_goods_receipts`, `fact_stock_movements`.

The model uses surrogate dimension keys and a shared calendar dimension. Purchase order dates, expected delivery dates, receipt dates and movement dates support time-based analysis.

## Operational workflows

- Multi-line purchase orders with material and warehouse assignments.
- Full and partial goods receipts with automatic purchase order status updates through a database trigger.
- Goods issues with available-stock validation.
- Stock transfers recorded as paired outbound and inbound ledger entries.
- Transactional posting and audit logging for operational writes.
- Master data creation and editing with validation and duplicate checks.

## ETL and analytics

`etl_pipeline.py` transforms operational data through staging into the dimensional warehouse. The pipeline performs reconciliation checks on record counts, financial values and key relationships. Refresh operations run in a database transaction.

Reporting includes open and all purchase orders, stock on hand, goods receipts, goods issues, stock transfers, movement history, supplier performance and advanced inventory analytics. CSV and Excel exports are supported. Stock on Hand Excel export was tested against the restored sample database.

### Power BI

The Power BI Desktop report uses seven dimensional warehouse tables and three report pages:

- **Home:** purchase order and receipt values, supplier analysis.
- **Procurement:** order counts, open orders, supplier comparisons and open order lines.
- **Inventory:** stock ledger, warehouse activity and movement counts.

Cloud connectivity was validated on 5 December 2026 using a dedicated read-only database role. The original local PBIX was preserved. PBIX files remain excluded from the public repository. Power BI Service publication and scheduled refresh are not configured.

## Validated demonstration data

The public SQL exports reproduce the original sample dataset. The cloud environment contains additional demonstration transactions and master data. These are fictional figures, not live business results.

| Metric | Restored sample | Cloud snapshot (5 Dec 2026) |
|---|---:|---:|
| Materials | 21 | 22 |
| Suppliers | 11 | 12 |
| Warehouses | 6 | 7 |
| Purchase orders | 7 | 9 |
| Purchase order lines | 10 | 13 |
| Goods receipts | 11 | 12 |
| Goods issues | 6 | 7 |
| Stock transfers | 3 | 4 |
| Stock movement ledger entries | 23 | 27 |
| Ordered value | $7,140.00 | $7,450.00 |
| Received value at PO prices | $7,125.00 | $7,128.00 |
| Outstanding PO value | $15.00 | $322.00 |
| Inventory value at standard prices | $6,339.50 | $6,339.50 |
| Estimated consumption value | $785.50 | $820.50 |

The original exports were restored into a separate local PostgreSQL database. ETL reconciliation, dashboard loading and authentication were tested there. Cloud ETL and key Power BI indicators were subsequently reconciled against Neon. A static inventory footer in Power BI remains to be updated.

## Repository structure

```text
GLSS-Supply-Chain-Management/
├── .gitignore
├── .streamlit/
│   ├── .gitignore
│   └── config.toml
├── Database/
│   ├── GLSS_Database_Schema.sql
│   ├── GLSS_Date_Data.sql
│   └── GLSS_Sample_Data.sql
├── app.py
├── auth.py
├── db.py
├── etl_pipeline.py
├── initialize_users.py
├── master_data.py
├── requirements.txt
└── README.md
```

## Local setup

### 1. Install dependencies

Use Python 3.14 and PostgreSQL 18 with the psql client. From the repository root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

### 2. Restore the database

Create a new, empty PostgreSQL database named `supply_chain_dw`. Run the following with an account authorized to create the schema objects:

```powershell
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Database_Schema.sql
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Date_Data.sql
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Sample_Data.sql
```

Use a compatible psql client because the exports contain COPY data and PostgreSQL client commands. Stop if an import fails. Do not restore over an existing operational database.

### 3. Configure private credentials

Create `.streamlit/secrets.toml` locally with your own connection details:

```toml
[postgres]
user = "YOUR_DATABASE_USER"
password = "YOUR_DATABASE_PASSWORD"
host = "localhost"
port = 5432
database = "supply_chain_dw"
```

Never commit this file. Use appropriately restricted accounts and verified TLS for hosted deployment. The public exports do not provision cloud database roles or their passwords.

### 4. Initialize application accounts

The public SQL exports deliberately exclude user accounts and password hashes.

```powershell
.\.venv\Scripts\python.exe initialize_users.py --database supply_chain_dw
```

Confirm the target database, select role 1 (Admin) or 2 (Management), and enter a unique username, email, full name and password of at least 12 characters. The script creates application roles as needed, hashes passwords with Argon2 and assigns the selected role. Existing accounts are not overwritten by design.

Run again to provision another account. The database connection must have sufficient account-provisioning permissions. Admin creation and login were tested against the restored database; Management creation through this public script and duplicate rejection have not been independently tested.

### 5. Refresh the warehouse and launch

```powershell
.\.venv\Scripts\python.exe etl_pipeline.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Run ETL with an account authorized to write staging and warehouse tables. Open the local URL printed by Streamlit and sign in. Run ETL again after operational changes, then refresh Power BI if applicable.

## Cloud security and limitations

| Database role | Responsibility |
|---|---|
| Database owner | Administration and ETL |
| `glss_app` | Restricted operational, authentication and analytical access |
| `glss_bi` | Read-only access to existing DW tables and views |

- Hosted Streamlit connectivity uses verified TLS. Admin and Management logins were tested on the deployed application.
- The BI role was tested through an encrypted PostgreSQL connection, with DW reads allowed and direct RAW access denied. Schema, table and view privileges were checked.
- Application passwords use Argon2. Operational write functions enforce Admin authorization. The shared application database role is not a separate database identity for each end user.
- Sessions expire after 30 minutes of inactivity. Login throttling is session-based, not a global brute-force defense.
- Credentials, private backups, private administration scripts and PBIX files are excluded from version control.
- Inventory valuation uses standard prices. The low-stock threshold of 10 units is illustrative, not a material-specific reorder policy. Quantities with incompatible units should not be aggregated.
- ETL upserts do not implement full source-deletion synchronization. Future warehouse objects may require additional grants.
- This is a portfolio demonstration, not a production identity service or a comprehensively security-tested ERP system.

## Project roadmap

- [x] Operational database, application and dimensional warehouse
- [x] Independent local restoration and reconciliation
- [x] Account provisioning and Admin login validation
- [x] Stock on Hand Excel export validation
- [x] GitHub publication
- [x] Neon PostgreSQL migration and ETL validation
- [x] Streamlit Community Cloud deployment and role-based login validation
- [x] Power BI Desktop cloud connectivity and key KPI reconciliation
- [ ] Dynamic inventory footer and report formatting refinements
- [ ] Optional scheduled ETL and Power BI refresh / Service publication
- [ ] Detailed technical and business logic documentation
- [ ] Portfolio presentation and LinkedIn announcement

## Author

Altin Salihi — portfolio project combining supply chain operations, ERP-inspired workflows, SQL, Python, data engineering and business intelligence.

All demonstration data is intended to be fictional. No affiliation with SAP or other ERP vendors is implied.

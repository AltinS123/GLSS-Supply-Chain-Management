# GLSS | Global Logistics & Supply Solutions

**End-to-end Supply Chain Management & Data Warehouse System**

GLSS is a fictional portfolio project that integrates ERP-inspired procurement and warehouse operations with relational database design, Python data engineering, interactive reporting and business intelligence.

## Business objectives

- Manage suppliers, materials and warehouses in a centralized system.
- Track purchase orders, partial deliveries and outstanding commitments.
- Record inventory receipts, issues and inter-warehouse transfers.
- Monitor inventory valuation, consumption and supplier performance.
- Transform operational transactions into analytical datasets for management reporting.

## Technology stack

| Layer | Technology |
|---|---|
| Operational application | Python, Streamlit |
| Database | PostgreSQL 18 |
| Database connectivity | SQLAlchemy, psycopg |
| Data engineering | Python, SQL, pandas |
| Report exports | CSV, Excel (openpyxl) |
| Authentication | Argon2, role-based application authorization |
| Business intelligence | Power BI, Streamlit analytics |
| Version control | Git, GitHub |
| Planned hosting | Neon PostgreSQL, Streamlit Community Cloud |

## Architecture

```mermaid
flowchart TD
    U[Admin and Management users] --> A[Streamlit application]
    A --> R[(RAW operational schema)]
    A --> S[(APP users, roles and audit)]
    R --> E[Python ETL pipeline]
    E --> T[(STAGING schema)]
    T --> D[(Data warehouse)]
    D --> B[Power BI]
    D --> M[Streamlit management analytics]
```

Operational screens read current operational data. Analytical reports use the last successful ETL refresh.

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

Movement codes are inspired by ERP inventory workflows; this project is not an SAP integration.

## Database design

The PostgreSQL database contains four schemas, 24 tables and 14 reporting views.

| Schema | Purpose |
|---|---|
| `raw` | Operational master data, purchase orders, receipts and stock movements |
| `staging` | Intermediate ETL datasets |
| `dw` | Dimensional model and analytical views |
| `app` | Users, roles, role assignments and audit logs |

### Dimensional model

**Dimensions:** `dim_material`, `dim_supplier`, `dim_warehouse`, `dim_date`.

**Facts:** `fact_purchase_orders`, `fact_goods_receipts`, `fact_stock_movements`.

The model uses surrogate dimension keys and a shared calendar dimension. Purchase order dates, expected delivery dates, receipt dates and movement dates support time-based analysis.

## Operational workflows

- Multi-line purchase orders with material and warehouse assignments.
- Full and partial goods receipts, with automatic purchase order status updates.
- Goods issues with available-stock validation.
- Stock transfers recorded as paired outbound and inbound ledger entries.
- Transactional posting and audit logging for operational writes.

## ETL and analytics

`etl_pipeline.py` transforms operational data through staging into the dimensional warehouse. The pipeline performs reconciliation checks on record counts, financial values and key relationships. Refresh is currently manual.

Reporting includes open and all purchase orders, stock on hand, goods receipts, goods issues, stock transfers, complete movement history, supplier performance and advanced inventory analytics. CSV and Excel exports are supported, with Excel generation powered by `openpyxl`. The Stock on Hand Excel export was successfully tested against the restored database, with all nine inventory records matching the validated sample dataset.

Power BI uses the dimensional warehouse for procurement and inventory analysis. The local PBIX file is excluded from publication pending review.

## Validated sample dataset

The following figures represent the restored fictional demonstration dataset, not live business results.

| Metric | Validated result |
|---|---:|
| Materials | 21 |
| Suppliers | 11 |
| Warehouses | 6 |
| Purchase orders | 7 |
| Purchase order lines | 10 |
| Goods receipts | 11 |
| Goods issues | 6 |
| Stock transfers | 3 |
| Stock movement ledger entries | 23 |
| Ordered value | $7,140.00 |
| Received value at PO prices | $7,125.00 |
| Outstanding PO value | $15.00 |
| Inventory value at standard prices | $6,339.50 |
| Estimated consumption value | $785.50 |

The database exports were restored into a separate local PostgreSQL database. ETL reconciliation, dashboard loading and authentication were tested against that restored environment.

## Repository structure

```text
GLSS-Supply-Chain-Management/
├── .gitignore
├── .streamlit/
│   └── .gitignore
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

Use Python 3.12 and PostgreSQL 18 with the `psql` client. From the repository root, on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

All required packages, including openpyxl, are included in `requirements.txt`. Local dependency validation passed with `pip check`.

### 2. Restore the database

Create a new, empty PostgreSQL database named `supply_chain_dw`. Run these commands from the repository root using a PostgreSQL account authorized to create the schema objects:

```powershell
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Database_Schema.sql
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Date_Data.sql
psql -U postgres -d supply_chain_dw -v ON_ERROR_STOP=1 -f Database/GLSS_Sample_Data.sql
```

The exports use PostgreSQL client commands and COPY data; use a compatible `psql` client rather than pasting them into a generic SQL editor. Stop if any import fails. Do not restore over an existing operational database.

### 3. Configure private credentials

Create `.streamlit/secrets.toml` locally with your own database connection details:

```toml
[postgres]
user = "YOUR_DATABASE_USER"
password = "YOUR_DATABASE_PASSWORD"
host = "localhost"
port = 5432
database = "supply_chain_dw"
```

Never commit this file. Use a dedicated, appropriately permissioned database account for hosted deployment.

### 4. Initialize application accounts

The public SQL exports deliberately exclude user accounts and password hashes.

Use the interactive account initialization script:

```powershell
.\.venv\Scripts\python.exe initialize_users.py --database supply_chain_dw
```

Confirm the target database and select the required role:

- 1 — Admin: administrative and operational access.
- 2 — Management: read-only access to authorized modules.

Enter a unique username, email address, full name and password containing at least 12 characters. The script creates the required application roles, hashes passwords using Argon2 and assigns the selected role. Existing accounts are not overwritten by design.

Run the script again to provision another account. The database connection must have sufficient permissions to create application accounts and role assignments.

Admin account creation, role assignment and successful application login were independently verified against a restored PostgreSQL database. Management account creation through this script and duplicate-account rejection have not yet been independently tested.

### 5. Refresh the warehouse and launch

```powershell
.\.venv\Scripts\python.exe etl_pipeline.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit and sign in using your provisioned account. Run the ETL again after operational changes to refresh analytical reports.

## Security and limitations

- Authentication is designed for a portfolio demonstration, not a production identity service.
- Passwords are verified using Argon2 hashes; operational write functions enforce administrator authorization.
- Sessions expire after 30 minutes of inactivity. Login throttling is session-based, not a global brute-force defense.
- Credentials, private backups, private account administration scripts and test scripts are excluded from version control.
- Public deployment requires restricted database permissions, encrypted connectivity and sanitized error messages. Cloud dependency compatibility remains to be verified.
- Inventory valuation uses standard prices. The low-stock threshold of 10 units is illustrative, not a material-specific reorder policy.
- Quantities should not be aggregated across incompatible units of measure. Some existing aggregate quantity displays require refinement.
- ETL upserts do not implement full source-deletion synchronization.
- Restoration and static source checks are not comprehensive security, concurrency or operational regression tests.

## Deployment roadmap

- [x] Local database, operational application and analytical warehouse
- [x] Independent local database restoration and reconciliation
- [x] Local Git initialization and private-file exclusions
- [x] Reproducible account provisioning documentation
- [x] Interactive account initialization and Admin login validation
- [x] Local Python dependency installation and compatibility validation
- [x] Stock on Hand Excel export validation
- [ ] Final repository review and GitHub publication
- [ ] Neon PostgreSQL migration and validation
- [ ] Streamlit Community Cloud deployment and read-only demonstration access
- [ ] Power BI publication review and cloud connectivity validation
- [ ] Portfolio presentation and LinkedIn announcement

## Author

Altin Salihi — portfolio project combining supply chain operations, ERP-inspired workflows, SQL, Python, data engineering and business intelligence.

All demonstration data is intended to be fictional. No affiliation with SAP or other technology providers is implied.

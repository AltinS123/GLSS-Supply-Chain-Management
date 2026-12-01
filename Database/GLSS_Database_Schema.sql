--
-- PostgreSQL database dump
--

\restrict RWBA2AtoeFFsMz9qVQDar6yMSbYNG0viy6GScT5fdw7LmKib8MbWg4PlxjbxS9l

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

-- Started on 2026-11-26 20:11:13

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- TOC entry 9 (class 2615 OID 81920)
-- Name: app; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA app;


--
-- TOC entry 8 (class 2615 OID 16389)
-- Name: dw; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA dw;


--
-- TOC entry 6 (class 2615 OID 16387)
-- Name: raw; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA raw;


--
-- TOC entry 7 (class 2615 OID 16388)
-- Name: staging; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA staging;


--
-- TOC entry 267 (class 1255 OID 90112)
-- Name: refresh_po_status(character varying); Type: FUNCTION; Schema: raw; Owner: -
--

CREATE FUNCTION raw.refresh_po_status(p_po_number character varying) RETURNS void
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    -- Lock the PO header during status calculation.
    PERFORM 1
    FROM raw.purchase_order_headers
    WHERE po_number = p_po_number
    FOR UPDATE;

    SELECT
        CASE
            WHEN COUNT(*) = 0 THEN 'Open'
            WHEN BOOL_AND(received_qty >= ordered_qty)
                THEN 'Completed'
            WHEN BOOL_OR(received_qty > 0)
                THEN 'Partially Received'
            ELSE 'Open'
        END
    INTO v_status
    FROM (
        SELECT
            i.item_number,
            i.quantity AS ordered_qty,
            COALESCE(SUM(gr.received_quantity), 0)
                AS received_qty
        FROM raw.purchase_order_items i
        LEFT JOIN raw.goods_receipts gr
            ON i.po_number = gr.po_number
            AND i.item_number = gr.item_number
        WHERE i.po_number = p_po_number
        GROUP BY i.item_number, i.quantity
    ) AS po_lines;

    UPDATE raw.purchase_order_headers
    SET po_status = v_status
    WHERE po_number = p_po_number
      AND po_status IN (
          'Open', 'Partially Received', 'Completed'
      )
      AND po_status IS DISTINCT FROM v_status;
END;
$$;


--
-- TOC entry 268 (class 1255 OID 90113)
-- Name: trg_update_po_status(); Type: FUNCTION; Schema: raw; Owner: -
--

CREATE FUNCTION raw.trg_update_po_status() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        PERFORM raw.refresh_po_status(OLD.po_number);
        RETURN OLD;

    ELSIF TG_OP = 'UPDATE' THEN
        PERFORM raw.refresh_po_status(NEW.po_number);

        IF OLD.po_number IS DISTINCT FROM NEW.po_number THEN
            PERFORM raw.refresh_po_status(OLD.po_number);
        END IF;

        RETURN NEW;

    ELSE
        PERFORM raw.refresh_po_status(NEW.po_number);
        RETURN NEW;
    END IF;
END;
$$;


SET default_table_access_method = heap;

--
-- TOC entry 266 (class 1259 OID 81973)
-- Name: audit_log; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.audit_log (
    audit_id bigint NOT NULL,
    user_id bigint,
    action character varying(100) NOT NULL,
    entity_type character varying(100),
    entity_id character varying(100),
    details jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- TOC entry 265 (class 1259 OID 81972)
-- Name: audit_log_audit_id_seq; Type: SEQUENCE; Schema: app; Owner: -
--

ALTER TABLE app.audit_log ALTER COLUMN audit_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME app.audit_log_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 263 (class 1259 OID 81942)
-- Name: roles; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.roles (
    role_id bigint NOT NULL,
    role_name character varying(50) NOT NULL,
    description text
);


--
-- TOC entry 262 (class 1259 OID 81941)
-- Name: roles_role_id_seq; Type: SEQUENCE; Schema: app; Owner: -
--

ALTER TABLE app.roles ALTER COLUMN role_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME app.roles_role_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 264 (class 1259 OID 81953)
-- Name: user_roles; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.user_roles (
    user_id bigint NOT NULL,
    role_id bigint NOT NULL,
    assigned_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- TOC entry 261 (class 1259 OID 81922)
-- Name: users; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.users (
    user_id bigint NOT NULL,
    username character varying(50) NOT NULL,
    email character varying(255) NOT NULL,
    password_hash text NOT NULL,
    full_name character varying(150),
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_login_at timestamp with time zone
);


--
-- TOC entry 260 (class 1259 OID 81921)
-- Name: users_user_id_seq; Type: SEQUENCE; Schema: app; Owner: -
--

ALTER TABLE app.users ALTER COLUMN user_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME app.users_user_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 240 (class 1259 OID 49194)
-- Name: dim_date; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.dim_date (
    date_key integer NOT NULL,
    full_date date NOT NULL,
    day_number integer,
    month_number integer,
    month_name character varying(20),
    quarter_number integer,
    year_number integer,
    week_number integer,
    day_name character varying(20),
    is_weekend boolean
);


--
-- TOC entry 233 (class 1259 OID 49153)
-- Name: dim_material; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.dim_material (
    material_key bigint NOT NULL,
    material_id character varying(20) NOT NULL,
    material_description character varying(150),
    category character varying(50),
    unit_of_measure character varying(20),
    standard_price numeric(12,2)
);


--
-- TOC entry 232 (class 1259 OID 49152)
-- Name: dim_material_material_key_seq; Type: SEQUENCE; Schema: dw; Owner: -
--

ALTER TABLE dw.dim_material ALTER COLUMN material_key ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME dw.dim_material_material_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 236 (class 1259 OID 49169)
-- Name: dim_supplier; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.dim_supplier (
    supplier_key bigint NOT NULL,
    supplier_id character varying(10) NOT NULL,
    supplier_name character varying(100),
    country character varying(50),
    supplier_category character varying(50)
);


--
-- TOC entry 235 (class 1259 OID 49168)
-- Name: dim_supplier_supplier_key_seq; Type: SEQUENCE; Schema: dw; Owner: -
--

ALTER TABLE dw.dim_supplier ALTER COLUMN supplier_key ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME dw.dim_supplier_supplier_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 239 (class 1259 OID 49185)
-- Name: dim_warehouse; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.dim_warehouse (
    warehouse_key bigint NOT NULL,
    warehouse_id character varying(10) NOT NULL,
    warehouse_name character varying(100),
    region character varying(50),
    warehouse_type character varying(50)
);


--
-- TOC entry 238 (class 1259 OID 49184)
-- Name: dim_warehouse_warehouse_key_seq; Type: SEQUENCE; Schema: dw; Owner: -
--

ALTER TABLE dw.dim_warehouse ALTER COLUMN warehouse_key ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME dw.dim_warehouse_warehouse_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 244 (class 1259 OID 57353)
-- Name: fact_goods_receipts; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.fact_goods_receipts (
    gr_id character varying(20) NOT NULL,
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    supplier_key bigint,
    material_key bigint,
    warehouse_key bigint,
    receipt_date_key integer,
    currency character varying(3),
    received_quantity numeric(12,2),
    unit_price numeric(12,2),
    received_value numeric(18,2)
);


--
-- TOC entry 242 (class 1259 OID 49210)
-- Name: fact_purchase_orders; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.fact_purchase_orders (
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    supplier_key bigint,
    material_key bigint,
    warehouse_key bigint,
    order_date_key integer,
    expected_delivery_date_key integer,
    po_status character varying(20),
    currency character varying(3),
    ordered_quantity numeric(12,2),
    unit_price numeric(12,2),
    po_line_value numeric(18,2)
);


--
-- TOC entry 247 (class 1259 OID 57402)
-- Name: fact_stock_movements; Type: TABLE; Schema: dw; Owner: -
--

CREATE TABLE dw.fact_stock_movements (
    movement_id character varying(20) NOT NULL,
    movement_date_key integer NOT NULL,
    material_key bigint NOT NULL,
    warehouse_key bigint NOT NULL,
    movement_type character varying(3) NOT NULL,
    movement_description character varying(30),
    quantity_change numeric(12,2) NOT NULL,
    reference_gr_id character varying(20),
    reference_document character varying(30)
);


--
-- TOC entry 248 (class 1259 OID 57428)
-- Name: vw_inventory_analytics; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_inventory_analytics AS
 SELECT m.material_id,
    m.material_description,
    m.category,
    m.unit_of_measure,
    w.warehouse_id,
    w.warehouse_name,
    w.region,
    m.standard_price,
    sum(f.quantity_change) AS stock_quantity,
    round((sum(f.quantity_change) * m.standard_price), 2) AS stock_value
   FROM ((dw.fact_stock_movements f
     JOIN dw.dim_material m ON ((f.material_key = m.material_key)))
     JOIN dw.dim_warehouse w ON ((f.warehouse_key = w.warehouse_key)))
  GROUP BY m.material_id, m.material_description, m.category, m.unit_of_measure, w.warehouse_id, w.warehouse_name, w.region, m.standard_price;


--
-- TOC entry 257 (class 1259 OID 73728)
-- Name: vw_advanced_inventory_analytics; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_advanced_inventory_analytics AS
 SELECT material_id,
    material_description,
    category,
    unit_of_measure,
    warehouse_id,
    warehouse_name,
    region,
    standard_price,
    stock_quantity,
    stock_value,
        CASE
            WHEN (stock_quantity < (0)::numeric) THEN 'Negative Stock'::text
            WHEN (stock_quantity = (0)::numeric) THEN 'Out of Stock'::text
            WHEN (stock_quantity <= (10)::numeric) THEN 'Low Stock'::text
            ELSE 'Available'::text
        END AS stock_status
   FROM dw.vw_inventory_analytics;


--
-- TOC entry 251 (class 1259 OID 65546)
-- Name: vw_all_purchase_orders; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_all_purchase_orders AS
 WITH receipts AS (
         SELECT fact_goods_receipts.po_number,
            fact_goods_receipts.item_number,
            sum(fact_goods_receipts.received_quantity) AS received_quantity
           FROM dw.fact_goods_receipts
          GROUP BY fact_goods_receipts.po_number, fact_goods_receipts.item_number
        )
 SELECT p.po_number,
    p.item_number,
    s.supplier_id,
    s.supplier_name,
    m.material_id,
    m.material_description,
    w.warehouse_id,
    w.warehouse_name,
    od.full_date AS order_date,
    ed.full_date AS expected_delivery_date,
    p.po_status,
    p.currency,
    p.ordered_quantity,
    COALESCE(r.received_quantity, (0)::numeric) AS received_quantity,
    GREATEST((p.ordered_quantity - COALESCE(r.received_quantity, (0)::numeric)), (0)::numeric) AS outstanding_quantity,
    p.unit_price,
    p.po_line_value,
    (GREATEST((p.ordered_quantity - COALESCE(r.received_quantity, (0)::numeric)), (0)::numeric) * p.unit_price) AS outstanding_value,
        CASE
            WHEN (COALESCE(r.received_quantity, (0)::numeric) >= p.ordered_quantity) THEN 'Fully Received'::text
            WHEN (COALESCE(r.received_quantity, (0)::numeric) > (0)::numeric) THEN 'Partially Received'::text
            ELSE 'Not Received'::text
        END AS fulfillment_status
   FROM ((((((dw.fact_purchase_orders p
     LEFT JOIN receipts r ON ((((r.po_number)::text = (p.po_number)::text) AND (r.item_number = p.item_number))))
     LEFT JOIN dw.dim_supplier s ON ((s.supplier_key = p.supplier_key)))
     LEFT JOIN dw.dim_material m ON ((m.material_key = p.material_key)))
     LEFT JOIN dw.dim_warehouse w ON ((w.warehouse_key = p.warehouse_key)))
     LEFT JOIN dw.dim_date od ON ((od.date_key = p.order_date_key)))
     LEFT JOIN dw.dim_date ed ON ((ed.date_key = p.expected_delivery_date_key)));


--
-- TOC entry 253 (class 1259 OID 65556)
-- Name: vw_complete_movement_history; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_complete_movement_history AS
 SELECT sm.movement_id,
    d.full_date AS movement_date,
    sm.movement_type,
    sm.movement_description,
    m.material_id,
    m.material_description,
    w.warehouse_id,
    w.warehouse_name,
    sm.quantity_change,
    abs(sm.quantity_change) AS movement_quantity,
        CASE
            WHEN (sm.quantity_change > (0)::numeric) THEN 'IN'::text
            WHEN (sm.quantity_change < (0)::numeric) THEN 'OUT'::text
            ELSE 'ZERO'::text
        END AS movement_direction,
    sm.reference_gr_id,
    sm.reference_document
   FROM (((dw.fact_stock_movements sm
     JOIN dw.dim_date d ON ((d.date_key = sm.movement_date_key)))
     JOIN dw.dim_material m ON ((m.material_key = sm.material_key)))
     JOIN dw.dim_warehouse w ON ((w.warehouse_key = sm.warehouse_key)));


--
-- TOC entry 254 (class 1259 OID 65561)
-- Name: vw_goods_issues_analysis; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_goods_issues_analysis AS
 SELECT movement_id,
    movement_date,
    material_id,
    material_description,
    warehouse_id,
    warehouse_name,
    quantity_change,
    (- quantity_change) AS issued_quantity,
    reference_document
   FROM dw.vw_complete_movement_history
  WHERE (((movement_type)::text = '201'::text) AND (quantity_change < (0)::numeric));


--
-- TOC entry 252 (class 1259 OID 65551)
-- Name: vw_goods_receipts_analysis; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_goods_receipts_analysis AS
 SELECT gr.gr_id,
    gr.po_number,
    gr.item_number,
    d.full_date AS receipt_date,
    s.supplier_id,
    s.supplier_name,
    m.material_id,
    m.material_description,
    w.warehouse_id,
    w.warehouse_name,
    gr.currency,
    gr.received_quantity,
    gr.unit_price,
    gr.received_value
   FROM ((((dw.fact_goods_receipts gr
     LEFT JOIN dw.dim_date d ON ((d.date_key = gr.receipt_date_key)))
     LEFT JOIN dw.dim_supplier s ON ((s.supplier_key = gr.supplier_key)))
     LEFT JOIN dw.dim_material m ON ((m.material_key = gr.material_key)))
     LEFT JOIN dw.dim_warehouse w ON ((w.warehouse_key = gr.warehouse_key)));


--
-- TOC entry 258 (class 1259 OID 73732)
-- Name: vw_inventory_consumption_analytics; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_inventory_consumption_analytics AS
 SELECT sm.movement_id,
    d.full_date AS movement_date,
    m.material_id,
    m.material_description,
    m.category,
    m.unit_of_measure,
    w.warehouse_id,
    w.warehouse_name,
    w.region,
    sm.movement_type,
    sm.movement_description,
    sm.reference_document,
    abs(sm.quantity_change) AS consumed_quantity,
    m.standard_price AS unit_price,
    round((abs(sm.quantity_change) * m.standard_price), 2) AS consumption_value
   FROM (((dw.fact_stock_movements sm
     JOIN dw.dim_material m ON ((sm.material_key = m.material_key)))
     JOIN dw.dim_warehouse w ON ((sm.warehouse_key = w.warehouse_key)))
     JOIN dw.dim_date d ON ((sm.movement_date_key = d.date_key)))
  WHERE ((sm.movement_type)::text = '201'::text);


--
-- TOC entry 224 (class 1259 OID 24582)
-- Name: materials; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.materials (
    material_id character varying(20) NOT NULL,
    material_description character varying(150),
    category character varying(50),
    unit_of_measure character varying(20),
    standard_price numeric(12,2)
);


--
-- TOC entry 229 (class 1259 OID 24650)
-- Name: stock_movements; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.stock_movements (
    movement_id character varying(20) NOT NULL,
    movement_date date NOT NULL,
    movement_type character varying(3) NOT NULL,
    material_id character varying(20) NOT NULL,
    warehouse_id character varying(10) NOT NULL,
    quantity_change numeric(12,2) NOT NULL,
    reference_gr_id character varying(20),
    reference_document character varying(30),
    CONSTRAINT chk_gr_movement CHECK (((((movement_type)::text = '101'::text) AND (quantity_change > (0)::numeric) AND (reference_gr_id IS NOT NULL)) OR (((movement_type)::text = ANY ((ARRAY['201'::character varying, '311'::character varying])::text[])) AND (reference_gr_id IS NULL)))),
    CONSTRAINT stock_movements_movement_type_check CHECK (((movement_type)::text = ANY ((ARRAY['101'::character varying, '201'::character varying, '311'::character varying])::text[]))),
    CONSTRAINT stock_movements_quantity_change_check CHECK ((quantity_change <> (0)::numeric))
);


--
-- TOC entry 223 (class 1259 OID 24576)
-- Name: warehouses; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.warehouses (
    warehouse_id character varying(10) NOT NULL,
    warehouse_name character varying(100),
    region character varying(50),
    warehouse_type character varying(50)
);


--
-- TOC entry 230 (class 1259 OID 32768)
-- Name: vw_inventory_valuation; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_inventory_valuation AS
 SELECT sm.warehouse_id,
    w.warehouse_name,
    sm.material_id,
    m.material_description,
    m.unit_of_measure,
    sum(sm.quantity_change) AS current_stock,
    m.standard_price AS unit_price,
    (sum(sm.quantity_change) * m.standard_price) AS stock_value
   FROM ((raw.stock_movements sm
     JOIN raw.materials m ON (((sm.material_id)::text = (m.material_id)::text)))
     JOIN raw.warehouses w ON (((sm.warehouse_id)::text = (w.warehouse_id)::text)))
  GROUP BY sm.warehouse_id, w.warehouse_name, sm.material_id, m.material_description, m.unit_of_measure, m.standard_price;


--
-- TOC entry 249 (class 1259 OID 65536)
-- Name: vw_open_purchase_orders; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_open_purchase_orders AS
 WITH received AS (
         SELECT fact_goods_receipts.po_number,
            fact_goods_receipts.item_number,
            sum(fact_goods_receipts.received_quantity) AS total_received
           FROM dw.fact_goods_receipts
          GROUP BY fact_goods_receipts.po_number, fact_goods_receipts.item_number
        )
 SELECT po.po_number,
    po.item_number,
    s.supplier_name,
    m.material_id,
    m.material_description,
    w.warehouse_name,
    d.full_date AS order_date,
    ed.full_date AS expected_delivery_date,
    po.po_status,
    po.currency,
    po.ordered_quantity,
    COALESCE(r.total_received, (0)::numeric) AS received_quantity,
    (po.ordered_quantity - COALESCE(r.total_received, (0)::numeric)) AS outstanding_quantity,
    po.unit_price,
    ((po.ordered_quantity - COALESCE(r.total_received, (0)::numeric)) * po.unit_price) AS outstanding_value
   FROM ((((((dw.fact_purchase_orders po
     LEFT JOIN received r ON ((((po.po_number)::text = (r.po_number)::text) AND (po.item_number = r.item_number))))
     LEFT JOIN dw.dim_supplier s ON ((po.supplier_key = s.supplier_key)))
     LEFT JOIN dw.dim_material m ON ((po.material_key = m.material_key)))
     LEFT JOIN dw.dim_warehouse w ON ((po.warehouse_key = w.warehouse_key)))
     LEFT JOIN dw.dim_date d ON ((po.order_date_key = d.date_key)))
     LEFT JOIN dw.dim_date ed ON ((po.expected_delivery_date_key = ed.date_key)))
  WHERE ((po.ordered_quantity - COALESCE(r.total_received, (0)::numeric)) > (0)::numeric);


--
-- TOC entry 245 (class 1259 OID 57386)
-- Name: vw_po_fulfillment; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_po_fulfillment AS
 WITH received AS (
         SELECT fact_goods_receipts.po_number,
            fact_goods_receipts.item_number,
            sum(fact_goods_receipts.received_quantity) AS received_quantity
           FROM dw.fact_goods_receipts
          GROUP BY fact_goods_receipts.po_number, fact_goods_receipts.item_number
        )
 SELECT po.po_number,
    po.item_number,
    s.supplier_name,
    m.material_description,
    m.unit_of_measure,
    w.warehouse_name,
    po.currency,
    po.ordered_quantity,
    COALESCE(r.received_quantity, (0)::numeric) AS received_quantity,
    (po.ordered_quantity - COALESCE(r.received_quantity, (0)::numeric)) AS outstanding_quantity,
    round(((100.0 * COALESCE(r.received_quantity, (0)::numeric)) / NULLIF(po.ordered_quantity, (0)::numeric)), 2) AS receipt_percentage,
    round((GREATEST((po.ordered_quantity - COALESCE(r.received_quantity, (0)::numeric)), (0)::numeric) * po.unit_price), 2) AS outstanding_value,
        CASE
            WHEN (COALESCE(r.received_quantity, (0)::numeric) = (0)::numeric) THEN 'Not Received'::text
            WHEN (COALESCE(r.received_quantity, (0)::numeric) < po.ordered_quantity) THEN 'Partially Received'::text
            WHEN (COALESCE(r.received_quantity, (0)::numeric) = po.ordered_quantity) THEN 'Fully Received'::text
            ELSE 'Over Received'::text
        END AS fulfillment_status
   FROM ((((dw.fact_purchase_orders po
     LEFT JOIN received r ON ((((po.po_number)::text = (r.po_number)::text) AND (po.item_number = r.item_number))))
     LEFT JOIN dw.dim_supplier s ON ((po.supplier_key = s.supplier_key)))
     LEFT JOIN dw.dim_material m ON ((po.material_key = m.material_key)))
     LEFT JOIN dw.dim_warehouse w ON ((po.warehouse_key = w.warehouse_key)));


--
-- TOC entry 250 (class 1259 OID 65541)
-- Name: vw_stock_on_hand; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_stock_on_hand AS
 SELECT m.material_id,
    m.material_description,
    w.warehouse_id,
    w.warehouse_name,
    sum(sm.quantity_change) AS stock_on_hand
   FROM ((dw.fact_stock_movements sm
     JOIN dw.dim_material m ON ((sm.material_key = m.material_key)))
     JOIN dw.dim_warehouse w ON ((sm.warehouse_key = w.warehouse_key)))
  GROUP BY m.material_id, m.material_description, w.warehouse_id, w.warehouse_name
 HAVING (sum(sm.quantity_change) <> (0)::numeric);


--
-- TOC entry 255 (class 1259 OID 65565)
-- Name: vw_stock_transfers_analysis; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_stock_transfers_analysis AS
 SELECT movement_id,
    movement_date,
    material_id,
    material_description,
    warehouse_id,
    warehouse_name,
    movement_direction,
    quantity_change,
    movement_quantity,
    reference_document
   FROM dw.vw_complete_movement_history
  WHERE ((movement_type)::text = '311'::text);


--
-- TOC entry 256 (class 1259 OID 65569)
-- Name: vw_supplier_performance; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_supplier_performance AS
 WITH receipt_dates AS (
         SELECT vw_goods_receipts_analysis.po_number,
            vw_goods_receipts_analysis.item_number,
            max(vw_goods_receipts_analysis.receipt_date) AS last_receipt_date
           FROM dw.vw_goods_receipts_analysis
          GROUP BY vw_goods_receipts_analysis.po_number, vw_goods_receipts_analysis.item_number
        ), po_lines AS (
         SELECT p.po_number,
            p.item_number,
            p.supplier_id,
            p.supplier_name,
            p.material_id,
            p.material_description,
            p.warehouse_id,
            p.warehouse_name,
            p.order_date,
            p.expected_delivery_date,
            p.po_status,
            p.currency,
            p.ordered_quantity,
            p.received_quantity,
            p.outstanding_quantity,
            p.unit_price,
            p.po_line_value,
            p.outstanding_value,
            p.fulfillment_status,
            rd.last_receipt_date,
                CASE
                    WHEN ((p.fulfillment_status = 'Fully Received'::text) AND (rd.last_receipt_date <= p.expected_delivery_date)) THEN 1
                    ELSE 0
                END AS on_time_completed_line,
                CASE
                    WHEN (p.fulfillment_status = 'Fully Received'::text) THEN 1
                    ELSE 0
                END AS completed_line,
                CASE
                    WHEN ((p.fulfillment_status = 'Fully Received'::text) AND (rd.last_receipt_date > p.expected_delivery_date)) THEN 1
                    ELSE 0
                END AS late_completed_line
           FROM (dw.vw_all_purchase_orders p
             LEFT JOIN receipt_dates rd ON ((((rd.po_number)::text = (p.po_number)::text) AND (rd.item_number = p.item_number))))
        )
 SELECT supplier_id,
    supplier_name,
    currency,
    count(DISTINCT po_number) AS po_documents,
    count(*) AS po_lines,
    count(*) FILTER (WHERE (outstanding_quantity > (0)::numeric)) AS open_po_lines,
    count(*) FILTER (WHERE (fulfillment_status = 'Fully Received'::text)) AS fully_received_lines,
    count(*) FILTER (WHERE (fulfillment_status = 'Partially Received'::text)) AS partially_received_lines,
    count(*) FILTER (WHERE (fulfillment_status = 'Not Received'::text)) AS not_received_lines,
    sum(po_line_value) AS ordered_value,
    sum((received_quantity * unit_price)) AS received_value_at_po_price,
    sum(outstanding_value) AS outstanding_value,
    round(((100.0 * sum((received_quantity * unit_price))) / NULLIF(sum(po_line_value), (0)::numeric)), 2) AS fulfillment_pct_value_weighted,
    sum(completed_line) AS completed_lines_with_delivery_result,
    sum(on_time_completed_line) AS on_time_completed_lines,
    sum(late_completed_line) AS late_completed_lines,
    round(((100.0 * (sum(on_time_completed_line))::numeric) / (NULLIF(sum(completed_line), 0))::numeric), 2) AS on_time_pct_completed_lines
   FROM po_lines
  GROUP BY supplier_id, supplier_name, currency;


--
-- TOC entry 259 (class 1259 OID 73737)
-- Name: vw_warehouse_performance; Type: VIEW; Schema: dw; Owner: -
--

CREATE VIEW dw.vw_warehouse_performance AS
 WITH inventory AS (
         SELECT vw_advanced_inventory_analytics.warehouse_id,
            vw_advanced_inventory_analytics.warehouse_name,
            vw_advanced_inventory_analytics.region,
            count(DISTINCT vw_advanced_inventory_analytics.material_id) AS materials_in_stock,
            count(*) AS inventory_records,
            round(sum(vw_advanced_inventory_analytics.stock_value), 2) AS total_stock_value,
            count(*) FILTER (WHERE (vw_advanced_inventory_analytics.stock_status = 'Low Stock'::text)) AS low_stock_records
           FROM dw.vw_advanced_inventory_analytics
          WHERE (vw_advanced_inventory_analytics.stock_quantity > (0)::numeric)
          GROUP BY vw_advanced_inventory_analytics.warehouse_id, vw_advanced_inventory_analytics.warehouse_name, vw_advanced_inventory_analytics.region
        ), consumption AS (
         SELECT vw_inventory_consumption_analytics.warehouse_id,
            count(*) AS goods_issue_records,
            round(sum(vw_inventory_consumption_analytics.consumption_value), 2) AS consumption_value
           FROM dw.vw_inventory_consumption_analytics
          GROUP BY vw_inventory_consumption_analytics.warehouse_id
        )
 SELECT i.warehouse_id,
    i.warehouse_name,
    i.region,
    i.materials_in_stock,
    i.inventory_records,
    i.total_stock_value,
    i.low_stock_records,
    COALESCE(c.goods_issue_records, (0)::bigint) AS goods_issue_records,
    COALESCE(c.consumption_value, (0)::numeric) AS consumption_value
   FROM (inventory i
     LEFT JOIN consumption c ON (((i.warehouse_id)::text = (c.warehouse_id)::text)));


--
-- TOC entry 228 (class 1259 OID 24634)
-- Name: goods_receipts; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.goods_receipts (
    gr_id character varying(20) NOT NULL,
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    receipt_date date NOT NULL,
    received_quantity numeric(12,2) NOT NULL,
    CONSTRAINT goods_receipts_received_quantity_check CHECK ((received_quantity > (0)::numeric))
);


--
-- TOC entry 226 (class 1259 OID 24594)
-- Name: purchase_order_headers; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.purchase_order_headers (
    po_number character varying(20) NOT NULL,
    supplier_id character varying(10) NOT NULL,
    order_date date NOT NULL,
    expected_delivery_date date,
    po_status character varying(20),
    currency character varying(3) DEFAULT 'USD'::character varying
);


--
-- TOC entry 227 (class 1259 OID 24608)
-- Name: purchase_order_items; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.purchase_order_items (
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    material_id character varying(20) NOT NULL,
    warehouse_id character varying(10) NOT NULL,
    quantity numeric(12,2) NOT NULL,
    unit_price numeric(12,2) NOT NULL
);


--
-- TOC entry 225 (class 1259 OID 24588)
-- Name: suppliers; Type: TABLE; Schema: raw; Owner: -
--

CREATE TABLE raw.suppliers (
    supplier_id character varying(10) NOT NULL,
    supplier_name character varying(100),
    country character varying(50),
    supplier_category character varying(50)
);


--
-- TOC entry 243 (class 1259 OID 57344)
-- Name: stg_goods_receipts; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_goods_receipts (
    gr_id character varying(20) NOT NULL,
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    receipt_date date NOT NULL,
    supplier_id character varying(10),
    material_id character varying(20),
    warehouse_id character varying(10),
    currency character varying(3),
    received_quantity numeric(12,2),
    unit_price numeric(12,2),
    received_value numeric(18,2)
);


--
-- TOC entry 231 (class 1259 OID 40960)
-- Name: stg_materials; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_materials (
    material_id character varying(20) NOT NULL,
    material_description character varying(150),
    category character varying(50),
    unit_of_measure character varying(20),
    standard_price numeric(12,2)
);


--
-- TOC entry 241 (class 1259 OID 49203)
-- Name: stg_purchase_orders; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_purchase_orders (
    po_number character varying(20) NOT NULL,
    item_number integer NOT NULL,
    supplier_id character varying(10),
    order_date date,
    expected_delivery_date date,
    po_status character varying(20),
    currency character varying(3),
    material_id character varying(20),
    warehouse_id character varying(10),
    quantity numeric(12,2),
    unit_price numeric(12,2),
    po_line_value numeric(18,2)
);


--
-- TOC entry 246 (class 1259 OID 57391)
-- Name: stg_stock_movements; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_stock_movements (
    movement_id character varying(20) NOT NULL,
    movement_date date NOT NULL,
    movement_type character varying(3) NOT NULL,
    movement_description character varying(30),
    material_id character varying(20) NOT NULL,
    warehouse_id character varying(10) NOT NULL,
    quantity_change numeric(12,2) NOT NULL,
    reference_gr_id character varying(20),
    reference_document character varying(30)
);


--
-- TOC entry 234 (class 1259 OID 49162)
-- Name: stg_suppliers; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_suppliers (
    supplier_id character varying(10) NOT NULL,
    supplier_name character varying(100),
    country character varying(50),
    supplier_category character varying(50)
);


--
-- TOC entry 237 (class 1259 OID 49178)
-- Name: stg_warehouses; Type: TABLE; Schema: staging; Owner: -
--

CREATE TABLE staging.stg_warehouses (
    warehouse_id character varying(10) NOT NULL,
    warehouse_name character varying(100),
    region character varying(50),
    warehouse_type character varying(50)
);


--
-- TOC entry 4985 (class 2606 OID 81983)
-- Name: audit_log audit_log_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (audit_id);


--
-- TOC entry 4979 (class 2606 OID 81950)
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (role_id);


--
-- TOC entry 4981 (class 2606 OID 81952)
-- Name: roles roles_role_name_key; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.roles
    ADD CONSTRAINT roles_role_name_key UNIQUE (role_name);


--
-- TOC entry 4983 (class 2606 OID 81961)
-- Name: user_roles user_roles_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.user_roles
    ADD CONSTRAINT user_roles_pkey PRIMARY KEY (user_id, role_id);


--
-- TOC entry 4973 (class 2606 OID 81940)
-- Name: users users_email_key; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- TOC entry 4975 (class 2606 OID 81936)
-- Name: users users_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (user_id);


--
-- TOC entry 4977 (class 2606 OID 81938)
-- Name: users users_username_key; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- TOC entry 4957 (class 2606 OID 49202)
-- Name: dim_date dim_date_full_date_key; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_date
    ADD CONSTRAINT dim_date_full_date_key UNIQUE (full_date);


--
-- TOC entry 4959 (class 2606 OID 49200)
-- Name: dim_date dim_date_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_date
    ADD CONSTRAINT dim_date_pkey PRIMARY KEY (date_key);


--
-- TOC entry 4941 (class 2606 OID 49161)
-- Name: dim_material dim_material_material_id_key; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_material
    ADD CONSTRAINT dim_material_material_id_key UNIQUE (material_id);


--
-- TOC entry 4943 (class 2606 OID 49159)
-- Name: dim_material dim_material_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_material
    ADD CONSTRAINT dim_material_pkey PRIMARY KEY (material_key);


--
-- TOC entry 4947 (class 2606 OID 49175)
-- Name: dim_supplier dim_supplier_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_supplier
    ADD CONSTRAINT dim_supplier_pkey PRIMARY KEY (supplier_key);


--
-- TOC entry 4949 (class 2606 OID 49177)
-- Name: dim_supplier dim_supplier_supplier_id_key; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_supplier
    ADD CONSTRAINT dim_supplier_supplier_id_key UNIQUE (supplier_id);


--
-- TOC entry 4953 (class 2606 OID 49191)
-- Name: dim_warehouse dim_warehouse_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_warehouse
    ADD CONSTRAINT dim_warehouse_pkey PRIMARY KEY (warehouse_key);


--
-- TOC entry 4955 (class 2606 OID 49193)
-- Name: dim_warehouse dim_warehouse_warehouse_id_key; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.dim_warehouse
    ADD CONSTRAINT dim_warehouse_warehouse_id_key UNIQUE (warehouse_id);


--
-- TOC entry 4967 (class 2606 OID 57360)
-- Name: fact_goods_receipts fact_goods_receipts_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_pkey PRIMARY KEY (gr_id);


--
-- TOC entry 4963 (class 2606 OID 49216)
-- Name: fact_purchase_orders fact_purchase_orders_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_pkey PRIMARY KEY (po_number, item_number);


--
-- TOC entry 4971 (class 2606 OID 57412)
-- Name: fact_stock_movements fact_stock_movements_pkey; Type: CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_stock_movements
    ADD CONSTRAINT fact_stock_movements_pkey PRIMARY KEY (movement_id);


--
-- TOC entry 4934 (class 2606 OID 24644)
-- Name: goods_receipts goods_receipts_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.goods_receipts
    ADD CONSTRAINT goods_receipts_pkey PRIMARY KEY (gr_id);


--
-- TOC entry 4926 (class 2606 OID 24587)
-- Name: materials materials_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.materials
    ADD CONSTRAINT materials_pkey PRIMARY KEY (material_id);


--
-- TOC entry 4930 (class 2606 OID 24602)
-- Name: purchase_order_headers purchase_order_headers_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_headers
    ADD CONSTRAINT purchase_order_headers_pkey PRIMARY KEY (po_number);


--
-- TOC entry 4932 (class 2606 OID 24618)
-- Name: purchase_order_items purchase_order_items_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_items
    ADD CONSTRAINT purchase_order_items_pkey PRIMARY KEY (po_number, item_number);


--
-- TOC entry 4936 (class 2606 OID 24663)
-- Name: stock_movements stock_movements_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.stock_movements
    ADD CONSTRAINT stock_movements_pkey PRIMARY KEY (movement_id);


--
-- TOC entry 4928 (class 2606 OID 24593)
-- Name: suppliers suppliers_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.suppliers
    ADD CONSTRAINT suppliers_pkey PRIMARY KEY (supplier_id);


--
-- TOC entry 4924 (class 2606 OID 24581)
-- Name: warehouses warehouses_pkey; Type: CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.warehouses
    ADD CONSTRAINT warehouses_pkey PRIMARY KEY (warehouse_id);


--
-- TOC entry 4965 (class 2606 OID 57352)
-- Name: stg_goods_receipts stg_goods_receipts_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_goods_receipts
    ADD CONSTRAINT stg_goods_receipts_pkey PRIMARY KEY (gr_id);


--
-- TOC entry 4939 (class 2606 OID 40965)
-- Name: stg_materials stg_materials_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_materials
    ADD CONSTRAINT stg_materials_pkey PRIMARY KEY (material_id);


--
-- TOC entry 4961 (class 2606 OID 49209)
-- Name: stg_purchase_orders stg_purchase_orders_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_purchase_orders
    ADD CONSTRAINT stg_purchase_orders_pkey PRIMARY KEY (po_number, item_number);


--
-- TOC entry 4969 (class 2606 OID 57401)
-- Name: stg_stock_movements stg_stock_movements_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_stock_movements
    ADD CONSTRAINT stg_stock_movements_pkey PRIMARY KEY (movement_id);


--
-- TOC entry 4945 (class 2606 OID 49167)
-- Name: stg_suppliers stg_suppliers_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_suppliers
    ADD CONSTRAINT stg_suppliers_pkey PRIMARY KEY (supplier_id);


--
-- TOC entry 4951 (class 2606 OID 49183)
-- Name: stg_warehouses stg_warehouses_pkey; Type: CONSTRAINT; Schema: staging; Owner: -
--

ALTER TABLE ONLY staging.stg_warehouses
    ADD CONSTRAINT stg_warehouses_pkey PRIMARY KEY (warehouse_id);


--
-- TOC entry 4937 (class 1259 OID 24679)
-- Name: ux_stock_gr_reference; Type: INDEX; Schema: raw; Owner: -
--

CREATE UNIQUE INDEX ux_stock_gr_reference ON raw.stock_movements USING btree (reference_gr_id) WHERE (reference_gr_id IS NOT NULL);


--
-- TOC entry 5010 (class 2620 OID 90114)
-- Name: goods_receipts trg_goods_receipt_po_status; Type: TRIGGER; Schema: raw; Owner: -
--

CREATE TRIGGER trg_goods_receipt_po_status AFTER INSERT OR DELETE OR UPDATE ON raw.goods_receipts FOR EACH ROW EXECUTE FUNCTION raw.trg_update_po_status();


--
-- TOC entry 5009 (class 2606 OID 81984)
-- Name: audit_log audit_log_user_id_fkey; Type: FK CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.audit_log
    ADD CONSTRAINT audit_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES app.users(user_id) ON DELETE SET NULL;


--
-- TOC entry 5007 (class 2606 OID 81967)
-- Name: user_roles user_roles_role_id_fkey; Type: FK CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.user_roles
    ADD CONSTRAINT user_roles_role_id_fkey FOREIGN KEY (role_id) REFERENCES app.roles(role_id) ON DELETE CASCADE;


--
-- TOC entry 5008 (class 2606 OID 81962)
-- Name: user_roles user_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.user_roles
    ADD CONSTRAINT user_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES app.users(user_id) ON DELETE CASCADE;


--
-- TOC entry 4999 (class 2606 OID 57366)
-- Name: fact_goods_receipts fact_goods_receipts_material_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_material_key_fkey FOREIGN KEY (material_key) REFERENCES dw.dim_material(material_key);


--
-- TOC entry 5000 (class 2606 OID 57381)
-- Name: fact_goods_receipts fact_goods_receipts_po_number_item_number_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_po_number_item_number_fkey FOREIGN KEY (po_number, item_number) REFERENCES dw.fact_purchase_orders(po_number, item_number);


--
-- TOC entry 5001 (class 2606 OID 57376)
-- Name: fact_goods_receipts fact_goods_receipts_receipt_date_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_receipt_date_key_fkey FOREIGN KEY (receipt_date_key) REFERENCES dw.dim_date(date_key);


--
-- TOC entry 5002 (class 2606 OID 57361)
-- Name: fact_goods_receipts fact_goods_receipts_supplier_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_supplier_key_fkey FOREIGN KEY (supplier_key) REFERENCES dw.dim_supplier(supplier_key);


--
-- TOC entry 5003 (class 2606 OID 57371)
-- Name: fact_goods_receipts fact_goods_receipts_warehouse_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_goods_receipts
    ADD CONSTRAINT fact_goods_receipts_warehouse_key_fkey FOREIGN KEY (warehouse_key) REFERENCES dw.dim_warehouse(warehouse_key);


--
-- TOC entry 4994 (class 2606 OID 49237)
-- Name: fact_purchase_orders fact_purchase_orders_expected_delivery_date_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_expected_delivery_date_key_fkey FOREIGN KEY (expected_delivery_date_key) REFERENCES dw.dim_date(date_key);


--
-- TOC entry 4995 (class 2606 OID 49222)
-- Name: fact_purchase_orders fact_purchase_orders_material_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_material_key_fkey FOREIGN KEY (material_key) REFERENCES dw.dim_material(material_key);


--
-- TOC entry 4996 (class 2606 OID 49232)
-- Name: fact_purchase_orders fact_purchase_orders_order_date_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_order_date_key_fkey FOREIGN KEY (order_date_key) REFERENCES dw.dim_date(date_key);


--
-- TOC entry 4997 (class 2606 OID 49217)
-- Name: fact_purchase_orders fact_purchase_orders_supplier_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_supplier_key_fkey FOREIGN KEY (supplier_key) REFERENCES dw.dim_supplier(supplier_key);


--
-- TOC entry 4998 (class 2606 OID 49227)
-- Name: fact_purchase_orders fact_purchase_orders_warehouse_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_purchase_orders
    ADD CONSTRAINT fact_purchase_orders_warehouse_key_fkey FOREIGN KEY (warehouse_key) REFERENCES dw.dim_warehouse(warehouse_key);


--
-- TOC entry 5004 (class 2606 OID 57418)
-- Name: fact_stock_movements fact_stock_movements_material_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_stock_movements
    ADD CONSTRAINT fact_stock_movements_material_key_fkey FOREIGN KEY (material_key) REFERENCES dw.dim_material(material_key);


--
-- TOC entry 5005 (class 2606 OID 57413)
-- Name: fact_stock_movements fact_stock_movements_movement_date_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_stock_movements
    ADD CONSTRAINT fact_stock_movements_movement_date_key_fkey FOREIGN KEY (movement_date_key) REFERENCES dw.dim_date(date_key);


--
-- TOC entry 5006 (class 2606 OID 57423)
-- Name: fact_stock_movements fact_stock_movements_warehouse_key_fkey; Type: FK CONSTRAINT; Schema: dw; Owner: -
--

ALTER TABLE ONLY dw.fact_stock_movements
    ADD CONSTRAINT fact_stock_movements_warehouse_key_fkey FOREIGN KEY (warehouse_key) REFERENCES dw.dim_warehouse(warehouse_key);


--
-- TOC entry 4990 (class 2606 OID 24645)
-- Name: goods_receipts fk_gr_po_item; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.goods_receipts
    ADD CONSTRAINT fk_gr_po_item FOREIGN KEY (po_number, item_number) REFERENCES raw.purchase_order_items(po_number, item_number);


--
-- TOC entry 4987 (class 2606 OID 24624)
-- Name: purchase_order_items fk_item_material; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_items
    ADD CONSTRAINT fk_item_material FOREIGN KEY (material_id) REFERENCES raw.materials(material_id);


--
-- TOC entry 4988 (class 2606 OID 24619)
-- Name: purchase_order_items fk_item_po; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_items
    ADD CONSTRAINT fk_item_po FOREIGN KEY (po_number) REFERENCES raw.purchase_order_headers(po_number);


--
-- TOC entry 4989 (class 2606 OID 24629)
-- Name: purchase_order_items fk_item_warehouse; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_items
    ADD CONSTRAINT fk_item_warehouse FOREIGN KEY (warehouse_id) REFERENCES raw.warehouses(warehouse_id);


--
-- TOC entry 4986 (class 2606 OID 24603)
-- Name: purchase_order_headers fk_po_supplier; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.purchase_order_headers
    ADD CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES raw.suppliers(supplier_id);


--
-- TOC entry 4991 (class 2606 OID 24664)
-- Name: stock_movements stock_movements_material_id_fkey; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.stock_movements
    ADD CONSTRAINT stock_movements_material_id_fkey FOREIGN KEY (material_id) REFERENCES raw.materials(material_id);


--
-- TOC entry 4992 (class 2606 OID 24674)
-- Name: stock_movements stock_movements_reference_gr_id_fkey; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.stock_movements
    ADD CONSTRAINT stock_movements_reference_gr_id_fkey FOREIGN KEY (reference_gr_id) REFERENCES raw.goods_receipts(gr_id);


--
-- TOC entry 4993 (class 2606 OID 24669)
-- Name: stock_movements stock_movements_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: raw; Owner: -
--

ALTER TABLE ONLY raw.stock_movements
    ADD CONSTRAINT stock_movements_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES raw.warehouses(warehouse_id);


-- Completed on 2026-11-26 20:11:13

--
-- PostgreSQL database dump complete
--

\unrestrict RWBA2AtoeFFsMz9qVQDar6yMSbYNG0viy6GScT5fdw7LmKib8MbWg4PlxjbxS9l


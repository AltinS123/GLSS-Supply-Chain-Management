--
-- PostgreSQL database dump
--

\restrict 6dJIQY7dNkUU6A3ysm0QnloegMPjkCK1I4TsY3ub8zb77vGSbqPlLbfil70HRSw

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

-- Started on 2026-11-26 20:28:40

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
-- TOC entry 5069 (class 0 OID 24582)
-- Dependencies: 224
-- Data for Name: materials; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.materials (material_id, material_description, category, unit_of_measure, standard_price) FROM stdin;
MAT001	Rice 25kg Bag	Food	BAG	22.50
MAT002	Sugar 50kg Bag	Food	BAG	35.00
MAT003	Cooking Oil 5L	Food	PCS	8.50
MAT004	Flour 25kg Bag	Food	BAG	17.00
MAT005	Pasta 1kg	Food	PCS	1.80
MAT006	Frozen Chicken 1kg	Food	KG	4.20
MAT007	Beef 1kg	Food	KG	9.50
MAT008	Milk 1L	Food	PCS	1.30
MAT009	Dishwashing Liquid 5L	Cleaning	PCS	7.50
MAT010	Floor Cleaner 5L	Cleaning	PCS	6.80
MAT011	Trash Bags Pack	Cleaning	PACK	4.50
MAT012	Hand Soap 500ml	Cleaning	PCS	2.20
MAT013	LED Bulb 20W	Maintenance	PCS	5.50
MAT014	Electrical Cable 100m	Maintenance	ROLL	85.00
MAT015	PVC Pipe 2m	Maintenance	PCS	12.00
MAT016	Water Filter	Maintenance	PCS	45.00
MAT017	A4 Paper 500 Sheets	Office	REAM	5.00
MAT018	Ballpoint Pens Box	Office	BOX	6.50
MAT019	Printer Toner	Office	PCS	65.00
MAT020	Safety Gloves Pack	Safety	PACK	9.00
MAT021	Coca-Cola Can 330ml	Beverage	EA	0.50
\.


--
-- TOC entry 5070 (class 0 OID 24588)
-- Dependencies: 225
-- Data for Name: suppliers; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.suppliers (supplier_id, supplier_name, country, supplier_category) FROM stdin;
SUP001	NorthStar Food Trading	Germany	Food
SUP002	GreenField Global Foods	Netherlands	Food
SUP003	Prime Harvest Supplies	Turkey	Food
SUP004	CleanPro Distribution	Poland	Cleaning
SUP005	HygienePlus Trading	Italy	Cleaning
SUP006	TechFix Industrial	Germany	Maintenance
SUP007	BuildRight Materials	Czech Republic	Maintenance
SUP008	OfficeLine Solutions	Austria	Office
SUP009	PaperPoint Global	Slovakia	Office
SUP010	SafeGuard Equipment	Denmark	Safety
SUP011	Global Beverage Trading	Poland	Beverage
\.


--
-- TOC entry 5071 (class 0 OID 24594)
-- Dependencies: 226
-- Data for Name: purchase_order_headers; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.purchase_order_headers (po_number, supplier_id, order_date, expected_delivery_date, po_status, currency) FROM stdin;
PO0005	SUP001	2026-11-09	2026-11-16	Open	USD
PO0001	SUP001	2026-11-06	2026-11-15	Completed	USD
PO0002	SUP003	2026-11-06	2026-11-18	Completed	USD
PO0003	SUP006	2026-11-06	2026-11-20	Completed	USD
PO0004	SUP001	2026-11-08	2026-11-15	Completed	USD
PO0007	SUP011	2026-11-24	2026-12-01	Completed	USD
PO0006	SUP001	2026-11-24	2026-12-01	Completed	USD
\.


--
-- TOC entry 5068 (class 0 OID 24576)
-- Dependencies: 223
-- Data for Name: warehouses; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.warehouses (warehouse_id, warehouse_name, region, warehouse_type) FROM stdin;
WH001	North Distribution Center	Northern Region	Central
WH002	East Logistics Hub	Eastern Region	Regional
WH003	West Supply Depot	Western Region	Regional
WH004	South Operations Center	Southern Region	Project
WH005	Central Storage Facility	Central Region	Main Storage
WH006	Central Beverage Warehouse	Poland	Chill
\.


--
-- TOC entry 5072 (class 0 OID 24608)
-- Dependencies: 227
-- Data for Name: purchase_order_items; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.purchase_order_items (po_number, item_number, material_id, warehouse_id, quantity, unit_price) FROM stdin;
PO0001	10	MAT001	WH001	100.00	22.50
PO0001	20	MAT002	WH001	50.00	35.00
PO0002	10	MAT006	WH002	250.00	4.20
PO0002	20	MAT003	WH002	100.00	8.50
PO0003	10	MAT013	WH003	50.00	5.50
PO0004	10	MAT001	WH001	10.00	22.50
PO0005	10	MAT002	WH002	2.00	3.00
PO0005	20	MAT012	WH003	3.00	3.00
PO0006	10	MAT001	WH001	10.00	22.50
PO0007	10	MAT021	WH006	1000.00	0.50
\.


--
-- TOC entry 5073 (class 0 OID 24634)
-- Dependencies: 228
-- Data for Name: goods_receipts; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.goods_receipts (gr_id, po_number, item_number, receipt_date, received_quantity) FROM stdin;
GR0001	PO0001	10	2026-11-06	100.00
GR0002	PO0001	20	2026-11-06	50.00
GR0003	PO0002	10	2026-11-06	250.00
GR0004	PO0002	20	2026-11-06	100.00
GR0005	PO0003	10	2026-11-06	50.00
GR0006	PO0004	10	2026-11-09	3.00
GR0007	PO0007	10	2026-11-24	500.00
GR0008	PO0007	10	2026-11-24	500.00
GR0009	PO0004	10	2026-11-25	7.00
GR0010	PO0006	10	2026-11-25	4.00
GR0011	PO0006	10	2026-11-25	6.00
\.


--
-- TOC entry 5074 (class 0 OID 24650)
-- Dependencies: 229
-- Data for Name: stock_movements; Type: TABLE DATA; Schema: raw; Owner: -
--

COPY raw.stock_movements (movement_id, movement_date, movement_type, material_id, warehouse_id, quantity_change, reference_gr_id, reference_document) FROM stdin;
SM-GR0001	2026-11-06	101	MAT001	WH001	100.00	GR0001	PO0001
SM-GR0002	2026-11-06	101	MAT002	WH001	50.00	GR0002	PO0001
SM-GR0003	2026-11-06	101	MAT006	WH002	250.00	GR0003	PO0002
SM-GR0004	2026-11-06	101	MAT003	WH002	100.00	GR0004	PO0002
SM-GR0005	2026-11-06	101	MAT013	WH003	50.00	GR0005	PO0003
SM-GI0002	2026-11-07	201	MAT006	WH002	-40.00	\N	GI0002
SM-GI0001	2026-11-07	201	MAT001	WH001	-20.00	\N	GI0001
SM-TR0001-OUT	2026-11-07	311	MAT001	WH001	-30.00	\N	TR0001
SM-TR0001-IN	2026-11-07	311	MAT001	WH003	30.00	\N	TR0001
SM-GR0006	2026-11-09	101	MAT001	WH001	3.00	GR0006	PO0004
SM-GI0003	2026-11-11	201	MAT001	WH001	-1.00	\N	GI0003
SM-GI0004	2026-11-11	201	MAT001	WH001	-1.00	\N	GI0004
SM-TR0002-OUT	2026-11-11	311	MAT001	WH001	-5.00	\N	TR0002
SM-TR0002-IN	2026-11-11	311	MAT001	WH002	5.00	\N	TR0002
SM-GR0007	2026-11-24	101	MAT021	WH006	500.00	GR0007	PO0007
SM-GR0008	2026-11-24	101	MAT021	WH006	500.00	GR0008	PO0007
SM-GR0009	2026-11-25	101	MAT001	WH001	7.00	GR0009	PO0004
SM-GR0010	2026-11-25	101	MAT001	WH001	4.00	GR0010	PO0006
SM-GR0011	2026-11-25	101	MAT001	WH001	6.00	GR0011	PO0006
SM-GI0005	2026-11-25	201	MAT001	WH001	-1.00	\N	GI0005
SM-GI0006	2026-11-25	201	MAT021	WH006	-200.00	\N	GI0006
SM-TR0003-OUT	2026-11-25	311	MAT021	WH006	-300.00	\N	TR0003
SM-TR0003-IN	2026-11-25	311	MAT021	WH001	300.00	\N	TR0003
\.


-- Completed on 2026-11-26 20:28:40

--
-- PostgreSQL database dump complete
--

\unrestrict 6dJIQY7dNkUU6A3ysm0QnloegMPjkCK1I4TsY3ub8zb77vGSbqPlLbfil70HRSw


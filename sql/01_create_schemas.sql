-- =====================================================================
-- 01. Database schemas
-- raw  - source data as is, without checks (landing layer)
-- core - cleaned data with types, keys and constraints
-- mart - analytical tables for reports and dashboards (stages 3-5)
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;

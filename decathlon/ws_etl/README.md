# WareETL — CSV -> warehouse
Load raw/*.csv into data.db (dedupe customers by cid, reject orphan orders whose cid/pid missing), build revenue-by-country + top-products, write out/summary.csv + log steps to etl_log.

-- WARNING: deletes all NEXUS DB tables and data. Used by `init_db.py --reset`.
DROP TABLE IF EXISTS order_items, orders, inventory, products, branches CASCADE;

# Database

SQLite through SQLAlchemy. The backend creates and fills it at the first start; nothing here has to be run by hand.

- `schema.sql`: all 35 tables, generated from the models, for reading.
- `models_and_migration/`: copies of the files in `Backend/app/db/`. `session.py` holds the migration: `init_db()` adds missing tables and columns and never deletes any. There is no separate migration tool.
- `seed_data/`: the supplied files: 30 categories, 20 departments, 800 past cases.
- `policy_updates/`: the supplied V2, V3 and V4 updates and four faulty V3 files. They are activated by the administrator, not at the start.

No filled database is included, because it would hold accounts and complaints. The backend uses its own copies in `Backend/data` and `Backend/app/db`.

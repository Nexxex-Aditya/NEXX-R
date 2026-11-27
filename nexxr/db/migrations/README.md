# Incremental migrations

Numbered `NNNN_description.sql` files applied in order after `schema.sql` and recorded
in `schema_migrations` with their SHA-256. Never edit a published migration — fix
forward with a new one. See `nexxr/db/migrate.py`.

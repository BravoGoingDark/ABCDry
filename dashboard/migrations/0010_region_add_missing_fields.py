from django.db import migrations

# (column, type) pairs added to the legacy "regions" table.
COLUMNS = [
    ('area_km2', 'numeric(12, 2) NULL'),
    ('country', 'varchar(100) NULL'),
    ('description', 'text NULL'),
    ('elevation_m', 'integer NULL'),
    ('latitude', 'numeric(10, 6) NULL'),
    ('longitude', 'numeric(10, 6) NULL'),
    ('radius_km', 'numeric(8, 2) DEFAULT 100.0 NOT NULL'),
]


def _existing_columns(schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        return {col.name for col in connection.introspection.get_table_description(cursor, 'regions')}


def add_columns(apps, schema_editor):
    # PostgreSQL has ADD COLUMN IF NOT EXISTS; other backends (SQLite, the
    # settings' default when no database is configured) do not, so the
    # missing columns are looked up first. Same result on both.
    have = _existing_columns(schema_editor)
    for name, ddl in COLUMNS:
        if name not in have:
            schema_editor.execute(f'ALTER TABLE regions ADD COLUMN {name} {ddl}')


def drop_columns(apps, schema_editor):
    have = _existing_columns(schema_editor)
    for name, _ddl in reversed(COLUMNS):
        if name in have:
            schema_editor.execute(f'ALTER TABLE regions DROP COLUMN {name}')


class Migration(migrations.Migration):
    """Add Region columns to the database.

    Django's state already knows about these fields from migration 0008
    (SeparateDatabaseAndState), so no state_operations are needed here.
    """

    dependencies = [
        ('dashboard', '0008_agriculturalmetrics_latitude_and_more'),
    ]

    operations = [
        migrations.RunPython(add_columns, drop_columns),
    ]

import django.contrib.gis.db.models.fields
from django.contrib.postgres.operations import CreateExtension
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("routing", "0002_fuelstation_latitude_fuelstation_longitude"),
    ]

    operations = [
        CreateExtension("postgis"),
        migrations.AddField(
            model_name="fuelstation",
            name="location",
            field=django.contrib.gis.db.models.fields.PointField(
                blank=True, geography=True, null=True, srid=4326
            ),
        ),
        # Backfill from already-geocoded rows so a fresh geocode run isn't needed.
        migrations.RunSQL(
            sql=(
                "UPDATE routing_fuelstation "
                "SET location = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) "
                "WHERE latitude IS NOT NULL AND longitude IS NOT NULL;"
            ),
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]

from django.db import migrations


def shorten(apps, schema_editor):
    """What the watcher kept about somebody without cookies ended in the last page's address, which can be a private link."""
    rows = apps.get_model("scraper_check", "WatchedAddress").objects.using(schema_editor.connection.alias)
    for pk, detail in list(rows.filter(reason="nocookie", detail__contains=", last /").values_list("pk", "detail")):
        rows.filter(pk=pk).update(detail=detail.split(", last /")[0])


class Migration(migrations.Migration):

    dependencies = [
        ("scraper_check", "0003_learning"),
    ]

    operations = [
        migrations.RunPython(shorten, migrations.RunPython.noop, elidable=True),
    ]

# Businesses gain a sub-template (زیرقالب): the concrete trade inside
# their template, driving modules/terminology/invoice profile/catalog.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0053_remove_manufacturing'),
    ]

    operations = [
        migrations.AddField(
            model_name='business',
            name='subtemplate_key',
            field=models.CharField(blank=True, default='', max_length=32, verbose_name='زیرقالب شغلی'),
        ),
    ]

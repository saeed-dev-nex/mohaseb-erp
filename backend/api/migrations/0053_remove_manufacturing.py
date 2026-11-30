# The manufacturing module (BOM + production orders) is removed at the
# owner's decision (2026-11-30): the target trades are services and
# goods-selling, which do not need production costing. Historical stock
# movements keep their in_production/out_production kinds.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0052_invoicepayment_journal_entry'),
    ]

    operations = [
        migrations.DeleteModel(
            name='ProductionConsumption',
        ),
        migrations.DeleteModel(
            name='ProductionOrder',
        ),
        migrations.DeleteModel(
            name='BomLine',
        ),
        migrations.DeleteModel(
            name='BillOfMaterials',
        ),
    ]

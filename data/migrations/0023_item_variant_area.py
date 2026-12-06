import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0022_monster_short_name'),
    ]

    operations = [
        migrations.AddField(
            model_name='item',
            name='variant_area',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name='variant_items', to='data.area'),
        ),
    ]

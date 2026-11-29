"""Components are no longer a fixed list, so 3kdb can add new ones. Names are unique."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0004_adamantium_spelling'),
    ]

    operations = [
        migrations.AlterField(
            model_name='crafting_component',
            name='component_name',
            field=models.CharField(max_length=100, unique=True),
        ),
    ]

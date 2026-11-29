"""Items can weigh "It looks very heavy." (seen on the Jade Shield of Felines)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0007_item_examine_and_lore'),
    ]

    operations = [
        migrations.AlterField(
            model_name='item',
            name='weight',
            field=models.CharField(blank=True, choices=[('It looks very light.', 'It looks very light.'), ('It looks light.', 'It looks light.'), ("It doesn't look too heavy.", "It doesn't look too heavy."), ('It looks heavy.', 'It looks heavy.'), ('It looks very heavy.', 'It looks very heavy.'), ('It would take considerable effort to lift this.', 'It would take considerable effort to lift this.'), ("You'll most likely herniate a disc lifting this.", "You'll most likely herniate a disc lifting this.")], max_length=255),
        ),
    ]

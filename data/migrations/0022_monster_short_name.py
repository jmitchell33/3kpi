from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0021_monster_fights'),
    ]

    operations = [
        migrations.AddField(
            model_name='monster',
            name='short_name',
            field=models.CharField(blank=True, max_length=100),
        ),
    ]

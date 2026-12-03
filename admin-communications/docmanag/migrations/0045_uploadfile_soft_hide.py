from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('docmanag', '0044_ordereditlog'),
    ]

    operations = [
        migrations.AddField(model_name='uploadfile', name='is_hidden', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='uploadfile', name='hidden_at', field=models.DateTimeField(blank=True, null=True)),
    ]

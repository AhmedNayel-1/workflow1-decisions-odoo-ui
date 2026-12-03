import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('docmanag', '0043_executor_group_units'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='OrderEditLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('order_id_ref', models.IntegerField(db_index=True)),
                ('editor_name', models.CharField(blank=True, default='', max_length=80)),
                ('edited_at', models.DateTimeField(auto_now_add=True)),
                ('after_receipt', models.BooleanField(default=False)),
                ('changes', models.JSONField(default=list)),
                ('editor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'db_table': 'archive_order_edit_log', 'ordering': ['-edited_at', '-id']},
        ),
    ]

# -*- encoding: utf-8 -*-
"""ينشئ جداول نماذج الأرشيف «غير المُدارة» (كانت views/جداول في SQL Server) عند عدم وجودها.

يُستخدم على PostgreSQL قبل هجرات docmanag التي تحتاجها (0008 وما بعدها). آمن للتكرار.
"""
from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Create missing tables for unmanaged archive models (idempotent)."

    def handle(self, *args, **opts):
        existing = set(connection.introspection.table_names())
        todo = [m for m in apps.get_models()
                if not m._meta.managed and not m._meta.proxy and m._meta.db_table not in existing]
        if not todo:
            self.stdout.write("unmanaged tables: nothing to create")
            return
        with connection.schema_editor() as se:
            for model in todo:
                model._meta.managed = True
                try:
                    se.create_model(model)
                finally:
                    model._meta.managed = False
            # بدون قيود المفاتيح الأجنبية: هذه الجداول كانت views في القاعدة القديمة،
            # وبعضها يشير لجداول تُنشأ في هجرات لاحقة.
            se.deferred_sql = [d for d in se.deferred_sql if "FOREIGN KEY" not in str(d)]
        self.stdout.write("unmanaged tables created=%d" % len(todo))

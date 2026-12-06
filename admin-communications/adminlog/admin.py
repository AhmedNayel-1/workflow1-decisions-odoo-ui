from django.contrib import admin

from .models import ActionType, State, SubjectClass

for _m in (SubjectClass, ActionType):
    admin.site.register(_m, type("A", (admin.ModelAdmin,), {"list_display": ("name", "sort", "is_active"), "list_editable": ("sort", "is_active")}))
admin.site.register(State, type("A", (admin.ModelAdmin,), {"list_display": ("name", "tone", "sort", "is_active"), "list_editable": ("tone", "sort", "is_active")}))

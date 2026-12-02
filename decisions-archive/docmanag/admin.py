from django.contrib import admin
from .models import*

# Register your models here.

admin.site.register(OrderDetails)
admin.site.register(OrdersPost)
admin.site.register(emp_resevers)
#admin.site.register(EmpReservers)
admin.site.register(AllAllData)


# admin.py

#from .models import Document, DocumentFile

class DocumentFileInline(admin.TabularInline):
    model = DocumentFile
    extra = 1

class DocumentAdmin(admin.ModelAdmin):
    list_display = ('document_type', 'document_number', 'document_date', 'document_name', 'employee_name', 'hr_staff', 'source_department', 'status')
    list_filter = ('document_type', 'document_date', 'status', 'action')
    search_fields = ('document_name', 'employee_name', 'document_number', 'hr_staff__username')
    inlines = [DocumentFileInline]

admin.site.register(Document, DocumentAdmin)
admin.site.register(DocumentFile)

from django.contrib import admin
from django.utils.html import format_html
import json
from docmanag.models import QararKinds  # هنا المسار صحيح

# ملف: docmanag/admin.py
from django.contrib import admin
from django.utils.html import format_html
import json
from .models import QararKinds

# ملف: docmanag/admin.py
from django.contrib import admin
from django.utils.html import format_html
import json
from .models import QararKinds

# ملف: docmanag/admin.py
from django.contrib import admin
from django.utils.html import format_html
import json
from .models import QararKinds

# # ملف: docmanag/admin.py
# from django.contrib import admin
# from django.utils.html import format_html
# import json
# from .models import QararKinds
# @admin.register(QararKinds)
# class QararKindsAdmin(admin.ModelAdmin):
#     list_display = ('id', 'help_name', 'catogry_name', 'required_fields_preview')
#     list_display_links = ('id', 'help_name')
#     search_fields = ('help_name', 'catogry_name')
#     ordering = ('help_name',)

#     def required_fields_preview(self, obj):
#         raw = getattr(obj, 'fields_config', None)

#         if not raw or not str(raw).strip():
#             return format_html('<span style="color:#bbb;">— لا توجد بيانات —</span>')

#         raw_str = str(raw).strip()

#         # محاولة قراءة JSON
#         try:
#             data = json.loads(raw_str)
#         except:
#             # محاولة تصليح JSON شائع
#             try:
#                 fixed = raw_str

#                 # لو مفيش أقواس، هنضيف
#                 if not fixed.startswith('{'):
#                     fixed = '{' + fixed
#                 if not fixed.endswith('}'):
#                     fixed = fixed + '}'

#                 data = json.loads(fixed)
#             except:
#                 return format_html(
#                     '<span style="color:red;font-weight:bold;">خطأ في الـ JSON<br>'
#                     f'<small style="background:#ffebee;padding:5px;border-radius:4px;display:block;">{raw_str[:120]}</small>'
#                     '</span>'
#                 )

#         # لازم dict
#         if not isinstance(data, dict):
#             return format_html('<span style="color:orange;">البيانات يجب أن تكون داخل {{ }}</span>')

#         # قاموس الترجمة
#         translate = {
#             'old_grade': 'الدرجة القديمة',
#             'new_grade': 'الدرجة الجديدة',
#             'old_department': 'الإدارة القديمة',
#             'new_department': 'الإدارة الجديدة',
#             'penalty_days': 'عدد أيام الجزاء',
#             'actual_start_date': 'تاريخ البداية',
#             'actual_end_date': 'تاريخ النهاية',
#         }

#         fields = []

#         for key, value in data.items():
#             # تنظيف المفتاح من أي تنصيص
#             clean_key = key.replace('"', '').replace("'", '').strip()

#             # لو القيمة Boolean (True/False) أو string بتسوى True
#             val_str = str(value).lower()
#             if val_str in ('true', '1', 'yes'):
#                 arabic = translate.get(clean_key, clean_key)
#                 fields.append(arabic)

#         if not fields:
#             return format_html('<span style="color:#aaa;">فارغ</span>')

#         badges = "  ".join([
#             f'<span style="background:#1e88e5;color:white;padding:6px 14px;border-radius:30px;font-size:13px;">{f}</span>'
#             for f in fields
#         ])

#         return format_html(badges)

#     required_fields_preview.short_description = "الحقول المطلوبة عند التنفيذ"
FIELDS_CHOICES = [
    ('old_grade', 'الدرجة القديمة'),
    ('new_grade', 'الدرجة الجديدة'),
    ('old_department', 'الإدارة القديمة'),
    ('new_department', 'الإدارة الجديدة'),
    ('penalty_days', 'عدد أيام الجزاء'),
    ('actual_start_date', 'تاريخ البداية الفعلي'),
    ('actual_end_date', 'تاريخ النهاية الفعلي'),
    ('reason', 'السبب'),
    ('notes', 'ملاحظات إضافية'),
]



# استبدل الكود كله بالنسخة دي (انسخها كده بالظبط وخلاص)

import json
from django.contrib import admin
from django import forms
from django.utils.html import format_html
from .models import QararKinds


class QararKindsAdminForm(forms.ModelForm):

    fields_text = forms.CharField(
        widget=forms.Textarea(attrs={
            'rows': 14,
            'class': 'vLargeTextField',
            'style': 'font-family: Tajawal, sans-serif; font-size: 17px; direction: rtl; line-height: 2;',
            'placeholder': 'اكتب كل حقل مطلوب في سطر واحد\n'
                           'مثال:\n'
                           'الدرجة القديمة\n'
                           'الدرجة الجديدة\n'
                           'الإدارة القديمة\n'
                           'الإدارة الجديدة\n'
                           'عدد أيام الجزاء\n'
                           'تاريخ البداية الفعلي\n'
                           'السبب\n'
                           'ملاحظات إضافية'
        }),
        required=False,
        label="الحقول المطلوبة عند تنفيذ القرار:",
        help_text="اكتب كل حقل في سطر منفصل – النظام هيحوله تلقائيًا إلى JSON"
    )

    subtypes_text = forms.CharField(
        widget=forms.Textarea(attrs={
            'rows': 14,
            'class': 'vLargeTextField',
            'style': 'font-family: Tajawal, sans-serif; font-size: 17px; direction: rtl; line-height: 2;',
            'placeholder': 'اكتب كل نوع فرعي في سطر واحد\n'
                           'مثال:\n'
                           'نقل داخلي\n'
                           'نقل خارجي\n'
                           'إعارة داخلية\n'
                           'إعارة خارجية\n'
                           'انتداب'
        }),
        required=False,
        label="الأنواع الفرعية المتاحة:",
        help_text="اكتب كل نوع فرعي في سطر منفصل – النظام هيحوله تلقائيًا"
    )

    class Meta:
        model = QararKinds
        fields = ['help_name', 'catogry_name', 'old_code', 'catogry']

    # قاموس الترجمة (محدث وكامل)
    arabic_to_key = {
        'الدرجة القديمة': 'old_grade',
        'الدرجة الحالية': 'old_grade',
        'الدرجة الجديدة': 'new_grade',
        'الإدارة القديمة': 'old_department',
        'الإدارة الحالية': 'old_department',
        'الإدارة الجديدة': 'new_department',
        'عدد أيام الجزاء': 'penalty_days',
        'تاريخ البداية الفعلي': 'actual_start_date',
        'تاريخ النهاية الفعلي': 'actual_end_date',
        'السبب': 'reason',
        'ملاحظات': 'notes',
        'ملاحظات إضافية': 'notes',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # تحميل الحقول عند التعديل
        if self.instance.pk and self.instance.fields_config:
            try:
                data = self.instance.required_fields
                lines = []
                for key, cfg in data.items():
                    if cfg.get('required', False) or str(cfg).lower() in ('true', '1'):
                        # نبحث عن الاسم العربي
                        for arabic, eng in self.arabic_to_key.items():
                            if eng == key:
                                lines.append(arabic)
                                break
                        else:
                            lines.append(key.replace('_', ' ').title())
                self.initial['fields_text'] = "\n".join(lines)
            except:
                pass

        # تحميل الأنواع الفرعية
        if self.instance.pk and self.instance.subtypes_list:
            self.initial['subtypes_text'] = "\n".join(self.instance.subtypes_list)

    def save(self, commit=True):
        instance = super().save(commit=False)

        # الحقول المطلوبة
        text = self.cleaned_data.get('fields_text', '').strip()
        if text:
            lines = [line.strip() for line in text.split('\n') if line.strip()]
            config = {}
            for line in lines:
                key = self.arabic_to_key.get(line, line.strip())
                config[key] = True
            instance.fields_config = json.dumps(config, ensure_ascii=False)
        else:
            instance.fields_config = None

        # الأنواع الفرعية
        subtypes = self.cleaned_data.get('subtypes_text', '').strip()
        if subtypes and instance.help_name:
            lines = [line.strip() for line in subtypes.split('\n') if line.strip()]
            instance.subtypes_config = json.dumps(
                {instance.help_name.strip(): lines}, ensure_ascii=False
            )
        else:
            instance.subtypes_config = None

        if commit:
            instance.save()
        return instance


@admin.register(QararKinds)
class QararKindsAdmin(admin.ModelAdmin):
    list_display = ('id', 'help_name', 'catogry','catogry_name', 'fields_preview', 'subtypes_preview')
    list_display_links = ('id', 'help_name')
    search_fields = ('help_name','catogry', 'catogry_name')
    ordering = ('-catogry','old_code', 'help_name')
    form = QararKindsAdminForm

    def fields_preview(self, obj):
        if not obj.fields_config:
            return "—"
        try:
            data = obj.required_fields
            count = len([v for v in data.values() if v.get('required') or str(v).lower() == 'true'])
            return format_html(f'<b style="color:#0d6efd;">{count} حقول</b>')
        except:
            return "خطأ"
    fields_preview.short_description = "الحقول المطلوبة"

    def subtypes_preview(self, obj):
        subtypes = getattr(obj, 'subtypes_list', [])
        if not subtypes:
            return "—"
        count = len(subtypes)
        return format_html(f'<b style="color:#28a745;">{count} أنواع فرعية</b>')
    subtypes_preview.short_description = "الأنواع الفرعية"

    # ترتيب الحقول في الشاشة زي الصورة بالظبط
    def get_fields(self, request, obj=None):
        return ('help_name', 'catogry_name', 'old_code', 'catogry', 'fields_text', 'subtypes_text')

    # عرض الحقول بشكل أفقي عشان تبقى زي الصورة
    fieldsets = (
        (None, {
            'fields': ('help_name', 'catogry_name', 'old_code', 'catogry')
        }),
        ('الحقول المطلوبة عند تنفيذ القرار:', {
            'fields': ('fields_text',),
            'description': '<p style="color:#0d6efd; font-weight:bold; margin-top:20px;">اكتب كل حقل في سطر منفصل – النظام هيحوله تلقائيًا</p>'
        }),
        ('الأنواع الفرعية المتاحة:', {
            'fields': ('subtypes_text',),
            'description': '<p style="color:#28a745; font-weight:bold; margin-top:20px;">اكتب كل نوع فرعي في سطر منفصل – النظام هيحوله تلقائيًا</p>'
        }),
    )
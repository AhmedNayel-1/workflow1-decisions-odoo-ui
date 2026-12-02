# hr_decisions/templatetags/string_filters.py
from django import template

register = template.Library()

@register.filter
def split(value, separator="/"):
    """
    يقسم النص إلى قائمة باستخدام الفاصل.
    الاستخدام في القالب: {{ "5 / 3"|split:" / " }}
    """
    return value.split(separator)
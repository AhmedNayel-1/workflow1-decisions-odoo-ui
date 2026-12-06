
import json
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction, models
from docmanag.models import OrderDetails, Department
from .models import HRExecution
from django.db import connections as _dj_connections


def _reports_connection():
    """اتصال قاعدة بيانات التقارير (SQL Server)؛ يرجع للاتصال الافتراضي لو لم تُهيأ."""
    return _dj_connections["reports"] if "reports" in _dj_connections.databases else _dj_connections["default"]

@login_required
def execute(request, detail_id):
        # ====================== القاموس السحري (اللي شغال من 10 سنين) ======================
    ARABIC_TO_ENGLISH = {
        'الإدارة القديمة': 'old_department', 'الإدارة الحالية': 'old_department',
        'الجهة القديمة': 'old_department', 'الجهة الحالية': 'old_department',
        'الإدارة الجديدة': 'new_department', 'الجهة الجديدة': 'new_department',
        'جهة العمل الجديدة': 'new_department', 'اعتبارا من': 'actual_start_date',

        'الوظيفة القديمة': 'old_job_title', 'الوظيفة الحالية': 'old_job_title',
        'الوظيفة الجديدة': 'new_job_title',

        'الدرجة القديمة': 'old_grade', 'الدرجة الحالية': 'old_grade',
        'الدرجة الجديدة': 'new_grade', 'الدرجة المالية الجديدة': 'new_grade',

        'تاريخ النقل': 'actual_start_date', 'تاريخ التنفيذ': 'actual_start_date',
        'من تاريخ': 'actual_start_date',
        'الى تاريخ': 'actual_end_date',

        'عدد أيام الجزاء': 'penalty_days', 'نوع الجزاء': 'penalty_type',
        'مدة الإعارة': 'duration_months', 'جهة الإعارة': 'seconded_to',
        'نوع الإجازة': 'leave_type', 'نسبة الراتب': 'salary_percentage',
        'تاريخ إنهاء الخدمة': 'termination_date', 'سبب إنهاء الخدمة': 'termination_reason',
        'السبب': 'reason',
    }

    grades_list = [
        {"id": 24, "name": "ترقية الأولى", "short_name": "الأولى", "level": 4, "value": 5.00},
        {"id": 25, "name": "ترقية الثانية", "short_name": "الثانية", "level": 4, "value": 6.00},
        {"id": 26, "name": "ترقية الثالثة / اول الربط", "short_name": "الثالثة", "level": 4, "value": 7.00},
        {"id": 27, "name": "ترقية الرابعة", "short_name": "الرابعة", "level": 4, "value": 8.00},
        {"id": 28, "name": "ترقية الخامسة", "short_name": "الخامسة", "level": 4, "value": 9.00},
        {"id": 29, "name": "ترقية السادسة", "short_name": "السادسة", "level": 4, "value": 10.00},
        {"id": 30, "name": "ترقية مدير عام", "short_name": "مدير عام", "level": 4, "value": 3.00},
        {"id": 31, "name": "ترقية العالية", "short_name": "العالية", "level": 4, "value": 2.00},
        {"id": 32, "name": "ترقية كبير", "short_name": "كبير", "level": 4, "value": 4.00},
        {"id": 33, "name": "علاوة مؤهل / دبلوم / ماجستير", "short_name": "مؤهل / دبلوم / ماجستير", "level": 4, "value": 12.00},
        {"id": 34, "name": "علاوة تشجيعية", "short_name": "تشجيعيه", "level": 4, "value": 13.00},
        {"id": 35, "name": "تعديل لائحه لبدايه الربط", "short_name": "تعديل لائحه لبدايه الربط", "level": 4, "value": 14.00},
        {"id": 36, "name": "علاوة اعاده تعين", "short_name": "اعاده تعين", "level": 4, "value": 15.00},
        {"id": 37, "name": "علاوة بالخطا", "short_name": "علاوه بالخطا", "level": 4, "value": 16.00},
        {"id": 38, "name": "علاوة دورية", "short_name": "علاوه دوريه", "level": 4, "value": 17.00},
        {"id": 39, "name": "الممتازة", "short_name": "الممتازة", "level": 4, "value": 1.00},
        {"id": 9078, "name": "ترقية رئيس مجلس الادارة والعضو المنتدب", 
         "short_name": "رئيس مجلس الادارة والعضو المنتدب", "level": 4, "value": 0.00},
        {"id": 9270, "name": "لاتوجد", "short_name": "لاتوجد", "level": 4, "value": 11.00},
        {"id": 18004, "name": "عقود", "short_name": "عقود", "level": 4, "value": None},
    ]

    # one decision (id) can have several employees: take the first row instead of crashing
    detail = OrderDetails.objects.filter(id=detail_id).first()
    if detail is None:
        from django.http import Http404
        raise Http404('decision not found')
    order_post = detail.id

    decision_type = "غير محدد"
    fields_config = {}
    subtypes_list = []
    all_departments = Department.objects.all()
    
    # جلب نوع القرار بالطريقة القديمة
    try:
        if order_post and hasattr(order_post, 'id_help') and order_post.id_help:
            karar = order_post.id_help
            decision_type = karar.help_name.strip() if karar.help_name else "غير محدد"
            raw_fields = dict(karar.required_fields) if karar.required_fields else {}
            subtypes_list = getattr(karar, 'subtypes_list', [])

            # === الحقول الأساسية اللي لازم تظهر في كل قرار ===
            core_fields = {
                'old_grade': {'label': 'الدرجة الحالية', 'readonly': True},
                'old_job_title': {'label': 'الوظيفة الحالية', 'readonly': True},
                'old_department': {'label': 'الجهة الحالية', 'readonly': True},
                'new_grade': {'label': 'الدرجة المالية الجديدة', 'readonly': False},
                'new_job_title': {'label': 'الوظيفة الجديدة', 'readonly': False},
                'new_department': {'label': 'الجهة الجديدة', 'readonly': False},
                'actual_start_date': {'label': 'من تاريخ', 'readonly': False},
            }

            # قاموس معكوس: من الإنجليزي للعربي
            ENGLISH_TO_ARABIC = {v: k for k, v in ARABIC_TO_ENGLISH.items()}

            fields_config = {}
            for key, v in raw_fields.items():
                if key == "type":
                    continue

                # === تحديد المفتاح الإنجليزي والعربي ===
                if key in ARABIC_TO_ENGLISH:
                    # المفتاح عربي → نحوله لإنجليزي
                    eng_key = ARABIC_TO_ENGLISH[key]
                    arabic_label = key
                else:
                    # المفتاح إنجليزي
                    eng_key = key
                    arabic_label = ENGLISH_TO_ARABIC.get(eng_key, eng_key)

                # === تحديد readonly للحقول القديمة ===
                is_readonly = eng_key in ['old_grade', 'old_job_title', 'old_department']

                if isinstance(v, bool) and v:
                    fields_config[eng_key] = {
                        'arabic_label': arabic_label,
                        'type': 'text',
                        'required': True,
                        'readonly': is_readonly,
                        'value': '',
                    }
                elif isinstance(v, dict):
                    fields_config[eng_key] = {
                        'arabic_label': arabic_label,
                        **v,
                        'readonly': v.get('readonly', is_readonly),
                        'value': '',
                    }
                else:
                    fields_config[eng_key] = {
                        'arabic_label': arabic_label,
                        'type': 'text',
                        'required': False,
                        'readonly': is_readonly,
                        'value': '',
                    }

            # --- ضمان ظهور الحقول القديمة كـ readonly (حتى لو مش في required_fields) ---
            readonly_defaults = {
                'old_grade': 'الدرجة الحالية',
                'old_job_title': 'الوظيفة الحالية',
                'old_department': 'الجهة الحالية',
            }
            for eng_key, arabic_label in readonly_defaults.items():
                if eng_key not in fields_config:
                    fields_config[eng_key] = {
                        'arabic_label': arabic_label,
                        'type': 'text',
                        'required': False,
                        'readonly': True,
                        'value': '',
                    }

            # --- ضمان ظهور حقول "الجهة الجديدة" و"من تاريخ" في كل القرارات ---
            # common_fields = {
            #     'new_department': 'الجهة الجديدة',
            #     'actual_start_date': 'من تاريخ',
            # }
            for eng_key, arabic_label in common_fields.items():
                if eng_key not in fields_config:
                    fields_config[eng_key] = {
                        'arabic_label': arabic_label,
                        'type': 'text',
                        'required': False,
                        'readonly': False,
                        'value': '',
                    }

            # --- إضافة الحقول القديمة تلقائيًا (لو مش موجودة) ---
            for key, label in [
                ('old_grade', 'الدرجة الحالية'),
                ('old_job_title', 'الوظيفة الحالية'),
                ('old_department', 'الجهة الحالية'),
            ]:
                if key not in fields_config:
                    fields_config[key] = {
                        'arabic_label': label,
                        'type': 'text',
                        'required': False,
                        'readonly': True,
                        'value': '',
                    }

            # --- إضافة حقول شائعة في معظم القرارات ---
            for key, label in [
                ('new_department', 'الجهة الجديدة'),
                ('actual_start_date', 'من تاريخ'),
            ]:
                if key not in fields_config:
                    fields_config[key] = {
                        'arabic_label': label,
                        'type': 'text',
                        'required': False,
                        'readonly': False,
                        'value': '',
                    }
    except Exception as e:
        messages.error(request, f"خطأ: {e}")
    # ====================== بيانات الموظف الحالية ======================
    current_grade = getattr(detail, 'num_drga_text', '') or 'غير محدد'
    current_dept  = getattr(detail, 'department_text', '') or 'غير محدد'
    current_job   = getattr(detail, 'job_name', '') or 'غير محدد'

    # تعبئة الحقول القديمة تلقائيًا
    if 'old_grade' in fields_config:
        fields_config['old_grade']['value'] = current_grade
    if 'old_department' in fields_config:
        fields_config['old_department']['value'] = current_dept
    if 'old_job_title' in fields_config:
        fields_config['old_job_title']['value'] = current_job

        # ====================== تنفيذ القرار (POST) ======================
        # ====================== تنفيذ القرار (POST) ======================
    # ====================== تنفيذ القرار (POST) ======================
    if request.method == "POST":
        try:
            with transaction.atomic():
                execution = HRExecution(
                    order_detail_id=detail_id,
                    emp_id=detail.emptid,
                    executed_by=request.user,
                    decision_type=decision_type,
                    decision_subtype=request.POST.get('decision_subtype', '')[:250],
                )

                full_form_data = {}

                # 1. نعبي الحقول العادية بس — نستبعد new_department تمامًا من اللوب
                for eng_key in list(fields_config.keys()):
                    if eng_key == 'new_department':  # مهم جدًا: نخرج فورًا
                        continue

                    value = request.POST.get(eng_key, '').strip()
                    if value:
                        full_form_data[eng_key] = value
                        if hasattr(execution, eng_key):
                            # تحويل التواريخ
                            if eng_key.endswith('_date') and value:
                                from datetime import datetime
                                try:
                                    value = datetime.strptime(value, '%Y-%m-%d').date()
                                except:
                                    pass
                            setattr(execution, eng_key, value)

                # 2. الحقول القديمة
                execution.old_grade = current_grade
                execution.old_job_title = current_job
                execution.old_department = current_dept

                # 3. معالجة الجهة الجديدة — آخر حاجة في الدنيا
                # داخل الـ view بعد ما تتأكد إن الـ form صالح

                # ──────── كود واحد شغال 100% ────────
                # ضع هذا الكود مكان أي كود قديم بتاع new_department
                # معالجة الجهة الجديدة (لكل أنواع القرارات: نقل، ترقية، ندب، إلخ)
                new_dept_code = request.POST.get('new_department', '').strip()

                if new_dept_code and new_dept_code.isdigit():
                    try:
                        # التعديل الوحيد المطلوب: Deptl_Code بدل id
                        dept = Department.objects.get(Deptl_Code=int(new_dept_code))
                        dept_name = dept.Dept_Text or dept.categ_name or f"جهة ({new_dept_code})"

                        # حفظ اسم الجهة في تنفيذ القرار
                        execution.new_department = dept_name
                        full_form_data['new_department'] = dept_name

                        # اختياري: تحديث جهة الموظف في OrderDetails (لو عايز)
                        # detail.department = dept
                        # detail.save(update_fields=['department'])

                        messages.success(request, f"تم تحديد الجهة الجديدة: {dept_name}")

                    except Department.DoesNotExist:
                        # لو الكود غلط → نرجع للجهة القديمة + رسالة واضحة
                        dept_name = current_dept or "الجهة الحالية"
                        execution.new_department = dept_name
                        full_form_data['new_department'] = dept_name
                        messages.warning(request, f"الجهة المختارة (كود: {new_dept_code}) غير موجودة → تم استخدام الجهة الحالية")

                else:
                    # مفيش اختيار أو الحقل فاضي أو مش موجود في الفورم أصلاً
                    dept_name = current_dept or "الجهة الحالية"
                    execution.new_department = dept_name
                    full_form_data['new_department'] = dept_name
                    # عشان الفورم يعرضها لو رجع
                    # messages.info(request, "لم يتم اختيار جهة جديدة → تم استخدام الجهة الحالية")  # اختياري

                # 4. باقي الحقول الافتراضية
                execution.new_grade = execution.new_grade or execution.old_grade
                execution.new_job_title = execution.new_job_title or execution.old_job_title

                # 5. حفظ الإضافي
                import json
                execution.execution_extra = json.dumps(full_form_data, ensure_ascii=False)

                # 6. حفظ نهائي
                execution.save()

                detail.audit_1 = 1
                detail.save(update_fields=['audit_1'])

                messages.success(request, "تم تنفيذ القرار بنجاح")
                return render(request, 'hr_decisions/done.html', {'detail': detail})

        except Exception as e:
            messages.error(request, f"خطأ: {e}")
    
    # ====================== إرجاع الـ Context ======================
    context = {
        'detail': detail,
        'decision_type': decision_type,
        'fields_config': fields_config,
        'subtypes_list': subtypes_list,
        'all_departments': all_departments,
        # --- بيانات الموظف الحالية ---
        'current_grade': current_grade,
        'current_job': current_job,
        'current_dept': current_dept,
        'grades': grades_list
    }
    # --- حقول يجب إخفاؤها من قسم "بيانات القرار" ---
    EXCLUDED_FIELDS = ['old_grade', 'old_job_title', 'old_department']
    context['EXCLUDED_FIELDS'] = EXCLUDED_FIELDS
    return render(request, 'hr_decisions/execute.html', context)






from django.shortcuts import render, get_object_or_404 , redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from docmanag.models import OrderDetails, Department
from .models import HRExecution  ,CurrentEmployeeStatus 
import json
from datetime import datetime
from django.http import JsonResponse
from django.core.exceptions import FieldDoesNotExist
from django.urls import reverse
from django.http import HttpResponseRedirect

@login_required
def execute_single_decision(request, detail_id, empid, user_id):
    """
    تنفيذ قرار واحد
    تم تحديثها بالكامل لتدعم:
    - الحقول الجديدة (budget_impact_value, related_previous, link_type, execution_notes)
    - ربط تلقائي للعودة من الإجازة
    - تحديث effective_end_date تلقائيًا
    - توافق كامل مع السيجنال والنظام القديم
    """

    ARABIC_TO_ENGLISH = {
        'الإدارة القديمة': 'old_department', 'الإدارة الحالية': 'old_department',
        'الجهة القديمة': 'old_department', 'الجهة الحالية': 'old_department',
        'الإدارة الجديدة': 'new_department', 'الجهة الجديدة': 'new_department',
        'جهة العمل الجديدة': 'new_department', 'اعتبارا من': 'actual_start_date',
        'الوظيفة القديمة': 'old_job_title', 'الوظيفة الحالية': 'old_job_title',
        'الوظيفة الجديدة': 'new_job_title',
        'الدرجة القديمة': 'old_grade', 'الدرجة الحالية': 'old_grade',
        'الدرجة الجديدة': 'new_grade', 'الدرجة المالية الجديدة': 'new_grade',
        'تاريخ النقل': 'actual_start_date', 'تاريخ التنفيذ': 'actual_start_date',
        'من تاريخ': 'actual_start_date', 'الى تاريخ': 'actual_end_date',
        'عدد أيام الجزاء': 'penalty_days', 'نوع الجزاء': 'penalty_type',
        'مدة الإعارة': 'duration_months', 'جهة الإعارة': 'seconded_to',
        'نوع الإجازة': 'leave_type', 'نسبة الراتب': 'salary_percentage',
        'تاريخ إنهاء الخدمة': 'termination_date', 'سبب إنهاء الخدمة': 'termination_reason',
        'السبب': 'reason',
    }

    # إذا كان سوبر يوزر، ابحث بالمعرفات فقط وتجاهل شرط المستخدم المسؤول
    if request.user.is_superuser:
        detail = get_object_or_404(OrderDetails, id=detail_id, emptid=empid)
    else:
        # للمستخدم العادي، يجب أن يكون هو المسؤول عن هذا القرار
        detail = get_object_or_404(OrderDetails, id=detail_id, emptid=empid, responsible_user_id=user_id)

    order_post = detail.id
    decision_type = "غير محدد"
    fields_config = {}
    subtypes_list = []
    all_departments = Department.objects.all()

    current_grade = getattr(detail, 'num_drga_text', '') or 'غير محدد'
    current_dept  = getattr(detail, 'department_text', '') or 'غير محدد'
    current_job   = getattr(detail, 'job_name', '') or 'غير محدد'

    try:
        if order_post and hasattr(order_post, 'id_help') and order_post.id_help:
            karar = order_post.id_help
            decision_type = karar.help_name.strip() if karar.help_name else "غير محدد"
            raw_fields = dict(karar.required_fields) if karar.required_fields else {}
            subtypes_list = getattr(karar, 'subtypes_list', [])

            ENGLISH_TO_ARABIC = {v: k for k, v in ARABIC_TO_ENGLISH.items()}

            for key, v in raw_fields.items():
                if key == "type":
                    continue

                if key in ARABIC_TO_ENGLISH:
                    eng_key = ARABIC_TO_ENGLISH[key]
                    arabic_label = key
                else:
                    eng_key = key
                    arabic_label = ENGLISH_TO_ARABIC.get(eng_key, eng_key)

                is_readonly = eng_key in ['old_grade', 'old_job_title', 'old_department']

                config = {
                    'arabic_label': arabic_label,
                    'type': 'text',
                    'required': False,
                    'readonly': is_readonly,
                    'value': '',
                }

                if isinstance(v, bool) and v:
                    config['required'] = True
                elif isinstance(v, dict):
                    config.update(v)
                    if 'readonly' not in v:
                        config['readonly'] = is_readonly

                fields_config[eng_key] = config

            for key, label in [
                ('old_grade', 'الدرجة الحالية'),
                ('old_job_title', 'الوظيفة الحالية'),
                ('old_department', 'الجهة الحالية'),
            ]:
                if key not in fields_config:
                    fields_config[key] = {
                        'arabic_label': label,
                        'type': 'text',
                        'required': False,
                        'readonly': True,
                        'value': '',
                    }

            if 'old_grade' in fields_config:
                fields_config['old_grade']['value'] = current_grade
            if 'old_department' in fields_config:
                fields_config['old_department']['value'] = current_dept
            if 'old_job_title' in fields_config:
                fields_config['old_job_title']['value'] = current_job

    except Exception as e:
        messages.error(request, f"خطأ في تحميل بيانات القرار: {e}")

 

   

    from django.db.models import Prefetch, Q
    import logging

    logger = logging.getLogger(__name__)

    # ============================================
    # 1. جلب القرارات السابقة
    # ============================================

    # جلب التنفيذات مع العلاقات المتاحة فقط
    previous_executions_qs = HRExecution.objects.filter(
        emp_id=empid
    ).select_related(
        'executed_by',      # العلاقة الأولى المتاحة
        'related_previous'  # العلاقة الثانية المتاحة
    ).order_by('-executed_at')

    # أخذ أول 20 سجل
    previous_executions = list(previous_executions_qs[:20])

    logger.info(f"تم جلب {len(previous_executions)} تنفيذ سابق للموظف {empid}")

    # ============================================
    # 2. جلب تفاصيل الأوامر دفعة واحدة (محسّن)
    # ============================================

    # جمع جميع الـ IDs غير الفارغة
    order_ids = [
        p.order_detail_id 
        for p in previous_executions 
        if p.order_detail_id is not None  # أكثر أمانًا من if p.order_detail_id
    ]

    # إذا كان هناك IDs، نجلب البيانات دفعة واحدة
    order_details_map = {}
    if order_ids:
        # استعلام واحد فقط لجلب جميع تفاصيل الأوامر
        order_details_qs = OrderDetails.objects.filter(id__in=order_ids)
        
        # تحويلها لقاموس للوصول السريع O(1)
        order_details_map = {
            od.id: od.code_order 
            for od in order_details_qs
        }
        
        logger.info(f"تم جلب {len(order_details_map)} تفاصيل أمر")

    # ============================================
    # 3. إضافة رقم القرار لكل تنفيذ
    # ============================================

    for execution in previous_executions:
        if execution.order_detail_id:
            # البحث في القاموس بدلاً من استعلام جديد
            execution.display_code_order = order_details_map.get(
                execution.order_detail_id,
                "—"  # قيمة افتراضية إذا لم يوجد
            )
        else:
            execution.display_code_order = "—"

    # ============================================
    # 4. البحث عن القرار المقترح (للعودة/القطع)
    # ============================================

    # الكلمات المفتاحية للقرارات التي تحتاج قرار سابق
    RETURN_CUT_KEYWORDS = [
        'عودة من ندب',
        'عودة',
        'رجوع',
        'قطع',
        'إنهاء إجازة',
        'استئناف'
    ]

    # البادئات التي نريد حذفها
    PREFIXES_TO_REMOVE = [
        'عودة من ',
        'قطع ',
        'إنهاء ',
        'استئناف ',
        'رجوع من '
    ]

    # التحقق من نوع القرار
    is_return_or_cut = any(
        keyword in decision_type 
        for keyword in RETURN_CUT_KEYWORDS
    )

    suggested_previous = None

    if is_return_or_cut:
        # استخراج النوع الأساسي
        base_type = decision_type
        for prefix in PREFIXES_TO_REMOVE:
            base_type = base_type.replace(prefix, '')
        base_type = base_type.strip()
        
        logger.info(f"البحث عن قرار سابق من نوع: {base_type}")
        
        # البحث عن القرار المرشح
        candidate = previous_executions_qs.filter(
            decision_type__icontains=base_type,
            effective_end_date__isnull=True
        ).select_related('executed_by', 'related_previous').first()
        
        if candidate:
            # التحقق من وجود order_detail_id
            if candidate.order_detail_id:
                # محاولة الحصول على رقم القرار
                if candidate.order_detail_id in order_details_map:
                    # موجود في الـ map الذي جلبناه مسبقاً
                    code_order = order_details_map[candidate.order_detail_id]
                else:
                    # غير موجود، نجلبه بشكل منفصل
                    try:
                        order_detail = OrderDetails.objects.get(
                            id=candidate.order_detail_id
                        )
                        code_order = order_detail.code_order
                        # إضافته للـ map للمرات القادمة
                        order_details_map[candidate.order_detail_id] = code_order
                    except OrderDetails.DoesNotExist:
                        logger.warning(
                            f"تفاصيل الأمر ID={candidate.order_detail_id} غير موجودة"
                        )
                        code_order = "—"
                
                candidate.suggested_code_order = code_order
                candidate.display_code_order = code_order
                suggested_previous = candidate
                
                logger.info(
                    f"تم العثور على قرار مقترح: ID={candidate.id}, "
                    f"رقم القرار={code_order}"
                )
            else:
                logger.warning(
                    f"القرار المرشح (ID={candidate.id}) ليس له رقم أمر مرتبط"
                )
        else:
            logger.info(f"لم يتم العثور على قرار سابق من نوع: {base_type}")

    # ============================================
    # 5. النتيجة النهائية
    # ============================================
    # الآن لديك:
    # - previous_executions: قائمة بآخر 20 تنفيذ مع display_code_order
    # - suggested_previous: القرار المقترح (أو None)
    # - عدد الاستعلامات: 3 فقط (بدلاً من 22+)
    #   1. جلب التنفيذات
    #   2. جلب تفاصيل الأوامر دفعة واحدة
    #   3. جلب القرار المرشح



        
    if request.method == "POST":
        try:
            with transaction.atomic():
                execution = HRExecution(
                    order_detail_id=detail_id,
                    emp_id=detail.emptid,
                    executed_by=request.user,
                    decision_type=decision_type,
                    decision_subtype=request.POST.get('decision_subtype', '')[:250],
                     linked_order_detail=detail_id,
                )

                full_form_data = {}

                for eng_key in list(fields_config.keys()):
                    if eng_key == 'new_department':
                        continue

                    value = request.POST.get(eng_key, '').strip()
                    if value:
                        full_form_data[eng_key] = value
                        if hasattr(execution, eng_key):
                            if eng_key.endswith('_date') and value:
                                try:
                                    value = datetime.strptime(value, '%Y-%m-%d').date()
                                except:
                                    pass
                            setattr(execution, eng_key, value)

                execution.old_grade = current_grade
                execution.old_job_title = current_job
                execution.old_department = current_dept

                # معالجة الجهة الجديدة
                new_dept_code = request.POST.get('new_department', '').strip()
                if new_dept_code and new_dept_code.isdigit():
                    try:
                        dept = Department.objects.get(Deptl_Code=int(new_dept_code))
                        dept_name = dept.Dept_Text or dept.categ_name or f"جهة ({new_dept_code})"
                        execution.new_department = dept_name
                        full_form_data['new_department'] = dept_name
                    except Department.DoesNotExist:
                        execution.new_department = current_dept
                        full_form_data['new_department'] = current_dept
                else:
                    execution.new_department = current_dept
                    full_form_data['new_department'] = current_dept

                execution.new_grade = execution.new_grade or execution.old_grade
                execution.new_job_title = execution.new_job_title or execution.old_job_title

                # === تحديث حالة الموظف (ضمن الترانزاكشن) ===
                new_status = request.POST.get('employee_status')
                status_record = CurrentEmployeeStatus.objects.filter(Emptid=detail.emptid).first()
                if status_record and new_status:
                    status_record.Stuts_Text = new_status     
                    status_record.current_status = new_status
                    status_record.save()  # ✅ الآن داخل الترانزاكشن

                # الحقول الجديدة
                execution.budget_impact_value = int(request.POST.get('budget_impact_value', 0))

                related_id = request.POST.get('related_previous_execution')
                if related_id and related_id.isdigit():
                    execution.related_previous_id = int(related_id)
                elif is_return_or_cut and suggested_previous:
                    execution.related_previous = suggested_previous
                    execution.link_type = 'RETURN' if 'عودة' in decision_type else 'CUT'

                if not execution.link_type and execution.related_previous:
                    execution.link_type = 'RETURN' if 'عودة' in decision_type else 'CUT'

                execution.execution_notes = request.POST.get('execution_notes', '')[:500]
                execution.execution_extra = json.dumps(full_form_data, ensure_ascii=False)

                execution.save()

                detail.audit_1 = 1
                detail.save(update_fields=['audit_1'])

            # خارج الترانزاكشن
            messages.success(request, "تم تنفيذ القرار بنجاح وتحديث حالة الموظف تلقائيًا!")
            return redirect('docmanag:order_details', id=detail_id)

        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.exception(f"خطأ كامل في تنفيذ القرار detail_id={detail_id}, emp_id={detail.emptid if 'detail' in locals() else 'غير معروف'}")

            import traceback
            traceback.print_exc()

            messages.error(request, f"خطأ غير متوقع: {type(e).__name__}: {str(e)}")


    # ==================== GET: عرض النموذج ====================

    import logging
    logging.error(f"DEBUG: suggested_previous = {suggested_previous.id if suggested_previous else None}, code = {getattr(suggested_previous, 'display_code_order', 'None')}")
    logging.error(f"DEBUG: order_ids = {order_ids}")
    logging.error(f"DEBUG: map keys = {list(order_details_map.keys())}")
    context = {
        'detail': detail,
        'user_id': user_id,
        'decision_type': decision_type,
        'fields_config': fields_config,
        'subtypes_list': subtypes_list,
        'all_departments': all_departments,
        'current_grade': current_grade,
        'current_job': current_job,
        'current_dept': current_dept,
        'previous_executions': previous_executions,
        'suggested_previous': suggested_previous,
        'is_return_or_cut': is_return_or_cut,
        'EXCLUDED_FIELDS': ['old_grade', 'old_job_title', 'old_department'],
    }
   

    return render(request, 'hr_decisions/partials/execute_single.html', context)






from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum, Case, When, IntegerField, Value, BooleanField
from datetime import datetime
from .models import AllOrdersHrExecution, AllOrdersHrExecutionEmp

@login_required
def hr_dashboard(request):
    # 1. معالجة التاريخ والفلاتر
    selected_month = request.GET.get('month')
    if selected_month and len(selected_month) == 7:
        year, month = map(int, selected_month.split('-'))
    else:
        year, month = datetime.now().year, datetime.now().month

    selected_mgal = request.GET.get('mgal')
    selected_drga = request.GET.get('drga')
    selected_sector = request.GET.get('sector')

    # بناء الفلتر
    base_filter = Q(order_date__year=year, order_date__month=month)
    if selected_mgal: base_filter &= Q(num_mgal_text=selected_mgal)
    if selected_drga: base_filter &= Q(num_drga_text=selected_drga)
    if selected_sector: base_filter &= Q(sector_text=selected_sector)

    # 2. إحصائيات الموظفين
    emp_stats_filter = Q()
    if selected_sector: emp_stats_filter &= Q(sector_text=selected_sector)
    emps = AllOrdersHrExecutionEmp.objects.filter(emp_stats_filter)
    
    # 3. جلب القرارات المنفذة (للتأثير المالي)
    decisions = AllOrdersHrExecution.objects.filter(base_filter)
    executed_qs = decisions.filter(audit_1=1)

    # تقسيم البيانات للجداول الثلاثة
    # --- 5. القرارات المنفذة حسب التأثير المالي ---
    positive_orders = decisions.filter(audit_1=1, budget_impact_value=1).values(
        'emp_name', 'decision_subtype', 'order_code', 'order_date',
        'budget_impact_value', 'emptid', 'responsible_user_name',
        'decision_type', 'num_mgal_text', 'num_drga_text','help_name'
    )

    negative_orders = decisions.filter(audit_1=1, budget_impact_value=-1).values(
        'emp_name', 'decision_subtype', 'order_code', 'order_date',
        'budget_impact_value', 'emptid', 'responsible_user_name',
        'decision_type', 'num_mgal_text', 'num_drga_text','help_name'
    )

    neutral_orders = decisions.filter(audit_1=1, budget_impact_value=0).values(
        'emp_name', 'decision_subtype', 'order_code', 'order_date',
        'budget_impact_value', 'emptid', 'responsible_user_name',
        'decision_type', 'num_mgal_text', 'num_drga_text','help_name'
    )


    # 4. حساب الملخص المالي
    impact = executed_qs.aggregate(
        total_val=Sum('budget_impact_value'),
        count_pos=Count('pk', filter=Q(budget_impact_value=1)),
        count_neg=Count('pk', filter=Q(budget_impact_value=-1)),
        count_neu=Count('pk', filter=Q(budget_impact_value=0))
    )

    # 5. القرارات غير المنفذة وأحدث 20 حركة
    non_executed = AllOrdersHrExecution.objects.filter(
        base_filter,
        Q(audit_1=0) | Q(audit_1__isnull=True)  # أفضل من audit_1__in=[0, None]
        ).values(
            'decision_type', 'decision_subtype', 'order_code', 'order_date',
            'budget_impact_value', 'emptid', 'emp_name',
            'responsible_user_name', 'help_name', 'num_mgal_text', 'num_drga_text'
        ).annotate(count=Count('pk')).order_by('-order_date')
    #  --- 5. أحدث 20 قرار ---
    latest_decisions = AllOrdersHrExecution.objects.filter(
        base_filter
    ).values(
        'decision_type', 'decision_subtype', 'order_code', 'order_date',
        'budget_impact_value', 'emptid', 'emp_name',
        'responsible_user_name', 'help_name',
        'num_mgal_text', 'num_drga_text',
        'audit_1'  # مهم لتحديد حالة التنفيذ في التمبليت
    ).order_by('-order_date')[:20]

    # 6. جلب قيم الفلاتر (Dropdowns)
    mgals = AllOrdersHrExecution.objects.values_list('num_mgal_text', flat=True).distinct()
    drgas = AllOrdersHrExecution.objects.values_list('num_drga_text', flat=True).distinct()
    sectors = AllOrdersHrExecution.objects.values_list('sector_text', flat=True).distinct()

    context = {
        'total': emps.count(),
        'active': emps.filter(current_status='بالخدمة').count(),
        'on_leave': emps.filter(current_status='إجازة بدون مرتب').count(),
        'net': emps.filter(current_status='بالخدمة').count() - emps.filter(current_status='إجازة بدون مرتب').count(),
        'positive_orders': positive_orders,
        'negative_orders': negative_orders,
        'neutral_orders': neutral_orders,
        'impact_plus': impact['count_pos'] or 0,
        'impact_minus': impact['count_neg'] or 0,
        'impact_zero': impact['count_neu'] or 0,
        'impact_net': impact['total_val'] or 0,
        'executed_decisions': (impact['count_pos'] or 0) + (impact['count_neg'] or 0) + (impact['count_neu'] or 0),
        'non_executed': non_executed,
        'latest_decisions': latest_decisions,
        'selected_month': f"{year}-{month:02d}",
        'mgals': [m for m in mgals if m],
        'drgas': [d for d in drgas if d],
        'sectors': [s for s in sectors if s],
        'selected_mgal': selected_mgal, 'selected_drga': selected_drga, 'selected_sector': selected_sector
    }
    return render(request, 'hr_decisions/dashboard.html', context)







from django.shortcuts import render
from django.contrib.auth.decorators import login_required
connection = _reports_connection()
from datetime import datetime

#=================تجربه جوجل  -google- =======================
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
connection = _reports_connection()

# === 1. تعريف خرائط الأكواد (Mapping) والترتيب المطلوب ===

# ترتيب المجالات حسب الأكواد التي قدمتها
MGAL_DATA = [
    {'id': 299, 'name': 'هندسي'},
    {'id': 294, 'name': 'علوم و رياضه'},
    {'id': 297, 'name': 'مالي'},
    {'id': 290, 'name': 'تنميه اداريه'},
    {'id': 293, 'name': 'طبي'},
    {'id': 295, 'name': 'فني'},
    {'id': 296, 'name': 'قانوني'},
    {'id': 298, 'name': 'مكتبي'},
    {'id': 291, 'name': 'حرفي'},
    {'id': 292, 'name': 'خدمات معاونه'},
    {'id': 9271, 'name': 'لايوجد'},
]

# ترتيب الدرجات حسب الأكواد التي قدمتها
DRGA_DATA = [
    {'id': 36, 'name': 'الممتازة'},
    {'id': 35, 'name': 'العالية'},
    {'id': 34, 'name': 'مدير عام'},
    {'id': 33, 'name': 'كبير'},
    {'id': 37, 'name': 'رئيس مجلس الادارة والعضو المنتدب'},
    {'id': 32, 'name': 'الأولى'},
    {'id': 31, 'name': 'الثانية'},
    {'id': 30, 'name': 'الثالثة'},
    {'id': 29, 'name': 'الرابعة'},
    {'id': 28, 'name': 'الخامسة'},
    {'id': 27, 'name': 'السادسة'},
    {'id': 38, 'name': 'عقود'},
    {'id': 39, 'name': 'لاتوجد'},
  
]

# تحويل القوائم إلى قواميس للوصول السريع للأسماء
MGAL_MAP = {item['id']: item['name'] for item in MGAL_DATA}
DRGA_MAP = {item['id']: item['name'] for item in DRGA_DATA}

REPORT_COLUMNS = [
    {'code': 0,     'name': 'رئاسة مجلس الإدارة'}, 
    {'code': 239,  'name': 'قطاع ابو قير'},
    {'code': 242,  'name': 'مشروع ابو قير'},
    {'code': 240,  'name': 'السيوف'},
    {'code': 241,  'name': 'سيدى كرير'},
    {'code': 243,  'name': 'مشروع المديول'},
    {'code': 238,  'name': 'مطروح'},
    {'code': 264,  'name': 'قطاعات ش . فنية'},
    {'code': 637,  'name': 'قطاعات شئون ادارية وافراد'},
    {'code': 9356, 'name': 'قطاعات ش .مالية'},
    {'code': 258,  'name': 'القطاع القانونى'},
    {'code': 13747,'name': 'قطاعات الانتاج'},
    {'code': 236,  'name': 'كرموز'},
    {'code': 247,  'name': 'قطاع التفتيش و الجودة'},
    {'code': 269,  'name': 'قطاع المتابعة'},
]

MENTIONED_CODES = [col['code'] for col in REPORT_COLUMNS if col['code'] != 0]

# === 2. استعلام الـ Pivot المعتمد على الأكواد الرقمية ===


# === 3. الدالة الرئيسية (View) ===








## ==================بيانات الموظف =====================

import json
from django.shortcuts import render, get_object_or_404
from django.core.serializers.json import DjangoJSONEncoder

from hr_decisions.models import CurrentEmployeeStatus, HRExecution , EmployeeStatusHistory
from docmanag.models import OrderDetails




##================تقرير تقييم الاداء ===============#

# def employee_performance_report(request):
#     # جلب قيم الفلاتر وتنظيفها
#     query = request.GET.get('search', '').strip()
#     grade = request.GET.get('grade', '').strip()
#     dept = request.GET.get('dept', '').strip()
#     mgal = request.GET.get('mgal', '').strip()

#     # التحقق مما إذا كان هناك أي فلتر مستخدم
#     is_filtered = any([query, grade, dept, mgal])

#     if is_filtered:
#         # إذا وجد فلتر، نبدأ بالاستعلام الأساسي
#         employees = CurrentEmployeeStatus.objects.all()

#         # 1. فلترة البحث
#         if query:
#             employees = employees.filter(
#                 Q(Emp_Name__icontains=query) | Q(Emptid__icontains=query)
#             )

#         # 2. فلترة الدرجة
#         if grade:
#             employees = employees.filter(
#                 Q(Num_Drga_Text__icontains=grade) | Q(current_grade__icontains=grade)
#             )

#         # 3. فلترة الجهة
#         if dept:
#             employees = employees.filter(
#                 Q(Department_Text__icontains=dept) | Q(current_department__icontains=dept)
#             )

#         # 4. فلترة المجال
#         if mgal:
#             employees = employees.filter(Num_Mgal_Text__icontains=mgal)

#         # ترتيب النتائج
#         employees = employees.order_by('Emptid')
#     else:
#         # إذا لم يتم إرسال أي فلتر، يتم إرجاع قائمة فارغة دون الضغط على قاعدة البيانات
#         employees = CurrentEmployeeStatus.objects.none()

#     # جلب الخيارات للقوائم المنسدلة (تظل كما هي لكي يختار منها المستخدم)
#     distinct_grades = CurrentEmployeeStatus.objects.values_list('Num_Drga_Text', flat=True).distinct().exclude(Q(Num_Drga_Text__isnull=True) | Q(Num_Drga_Text=''))
#     distinct_depts = CurrentEmployeeStatus.objects.values_list('Department_Text', flat=True).distinct().exclude(Q(Department_Text__isnull=True) | Q(Department_Text=''))
#     distinct_mgals = CurrentEmployeeStatus.objects.values_list('Num_Mgal_Text', flat=True).distinct().exclude(Q(Num_Mgal_Text__isnull=True) | Q(Num_Mgal_Text=''))

#     context = {
#         'employees': employees,
#         'distinct_grades': sorted(list(set(distinct_grades))),
#         'distinct_depts': sorted(list(set(distinct_depts))),
#         'distinct_mgals': sorted(list(set(distinct_mgals))),
#         's_search': query,
#         's_grade': grade,
#         's_dept': dept,
#         's_mgal': mgal,
#         'count': employees.count() if is_filtered else 0,
#         'is_filtered': is_filtered, # مفيد لإظهار رسالة "يرجى البحث" في القالب
#     }

#     return render(request, 'hr_decisions/performance_report.html', context)


# def employee_performance_report(request):
#     # جلب قيم الفلاتر وتنظيفها
#     query = request.GET.get('search', '').strip()
#     grades = [value.strip() for value in request.GET.getlist('grade') if value.strip()]
#     depts = [value.strip() for value in request.GET.getlist('dept') if value.strip()]
#     mgals = [value.strip() for value in request.GET.getlist('mgal') if value.strip()]

#     # التحقق مما إذا كان هناك أي فلتر مستخدم
#     is_filtered = any([query, grades, depts, mgals])

#     if is_filtered:
#         # إذا وجد فلتر، نبدأ بالاستعلام الأساسي
#         employees = CurrentEmployeeStatus.objects.all()

#         # 1. فلترة البحث
#         if query:
#             employees = employees.filter(
#                 Q(Emp_Name__icontains=query) | Q(Emptid__icontains=query)
#             )

#         # 2. فلترة الدرجة
#         if grades:
#             grade_filter = Q()
#             for grade in grades:
#                 grade_filter |= Q(Num_Drga_Text__icontains=grade) | Q(current_grade__icontains=grade)
#             employees = employees.filter(grade_filter)

#         # 3. فلترة الجهة
#         if depts:
#             dept_filter = Q()
#             for dept in depts:
#                 dept_filter |= Q(Department_Text__icontains=dept) | Q(current_department__icontains=dept)
#             employees = employees.filter(dept_filter)

#         # 4. فلترة المجال
#         if mgals:
#             mgal_filter = Q()
#             for mgal in mgals:
#                 mgal_filter |= Q(Num_Mgal_Text__icontains=mgal)
#             employees = employees.filter(mgal_filter)

#         # ترتيب النتائج
#         employees = employees.order_by('Emptid')
#     else:
#         # إذا لم يتم إرسال أي فلتر، يتم إرجاع قائمة فارغة دون الضغط على قاعدة البيانات
#         employees = CurrentEmployeeStatus.objects.none()

#     # جلب الخيارات للقوائم المنسدلة (تظل كما هي لكي يختار منها المستخدم)
#     distinct_grades = CurrentEmployeeStatus.objects.values_list('Num_Drga_Text', flat=True).distinct().exclude(Q(Num_Drga_Text__isnull=True) | Q(Num_Drga_Text=''))
#     distinct_depts = CurrentEmployeeStatus.objects.values_list('Department_Text', flat=True).distinct().exclude(Q(Department_Text__isnull=True) | Q(Department_Text=''))
#     distinct_mgals = CurrentEmployeeStatus.objects.values_list('Num_Mgal_Text', flat=True).distinct().exclude(Q(Num_Mgal_Text__isnull=True) | Q(Num_Mgal_Text=''))

#     context = {
#         'employees': employees,
#         'distinct_grades': sorted(list(set(distinct_grades))),
#         'distinct_depts': sorted(list(set(distinct_depts))),
#         'distinct_mgals': sorted(list(set(distinct_mgals))),
#         's_search': query,
#         's_grade': grades,
#         's_dept': depts,
#         's_mgal': mgals,
#         'count': employees.count() if is_filtered else 0,
#         'is_filtered': is_filtered, # مفيد لإظهار رسالة "يرجى البحث" في القالب
#     }

#     return render(request, 'hr_decisions/performance_report.html', context)


    #============================================================
   # طباعه مراجعه التقارير
   #=============================================================

# your_app_name/views.py
from django.shortcuts import render
from django.http import HttpResponse
from django.template.loader import render_to_string
connection = _reports_connection()
import datetime as _dt

# محاولة استيراد WeasyPrint للـ PDF
try:
    from weasyprint import HTML
    WEASYPRINT_AVAILABLE = True
except ImportError:
    WEASYPRINT_AVAILABLE = False


def format_date_value(val):
    """دالة مساعدة لتنسيق التواريخ بأمان"""
    if isinstance(val, (_dt.date, _dt.datetime)):
        return val.strftime('%Y-%m-%d')
    return val if val else '-'


def get_hr_order_details(id_order):
    """جلب بيانات التسوية الإدارية من الـ View مباشرة بناءً على رقم القرار id_order"""
    
    # إغلاق الاتصال الحالي لضمان جلب الاتصال الجديد وتفادي أي Caching قديم
    if connection.connection:
        connection.close()

    # raw_query = """
    # SELECT * FROM human_r_ash.dbo.AN_reportsecretreview
    # WHERE id_order = %s;
    # """
    
    raw_query = """
    SELECT * FROM human_r_ash.dbo.AN_reportsecretreview
    WHERE id_order = %s
    ORDER BY  mgal_order, draga_order,ordee_desc;
    """

    
    with connection.cursor() as cursor:
        cursor.execute(raw_query, [id_order])
        columns = [col[0] for col in cursor.description]
        results = []
        for row in cursor.fetchall():
            row_dict = dict(zip(columns, row))
            # تنسيق كافة حقول التواريخ بدقة لتعرض بشكل صحيح في الجدول
            row_dict['BIRTHDATE_fmt'] = format_date_value(row_dict.get('BIRTHDATE'))
            row_dict['last_drga_fmt'] = format_date_value(row_dict.get('last_drga'))
            row_dict['date1_fmt'] = format_date_value(row_dict.get('date1'))
            row_dict['date2_fmt'] = format_date_value(row_dict.get('date2'))
            row_dict['date3_fmt'] = format_date_value(row_dict.get('date3'))
            row_dict['date4_fmt'] = format_date_value(row_dict.get('date4'))
            row_dict['date_tswia_fmt'] = format_date_value(row_dict.get('date_tswia'))
            row_dict['ddd_fmt'] = format_date_value(row_dict.get('ddd'))  # تنسيق تاريخ المؤهل (ddd)
            results.append(row_dict)
            
    return results



# --- demo deploy: some reports run raw SQL against the company SQL Server
# database, which does not exist in this SQLite demo. Show a friendly page
# instead of a 500 when that happens.
import functools as _functools

def demo_sqlserver_safe(view_func):
    @_functools.wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        try:
            return view_func(request, *args, **kwargs)
        except Exception:
            return render(request, 'hr_decisions/sqlserver_required.html', status=200)
    return _wrapped

@demo_sqlserver_safe
def hr_order_report_view(request, order_id=None):
    """الـ View الرئيسي لعرض التقرير ومعالجة رقم القرار المرسل عبر GET أو URL"""
    
    # 1. أولوية قراءة رقم القرار من نموذج البحث (GET parameters)
    get_order_id = request.GET.get('order_id')
    
    if get_order_id:
        target_order_id = get_order_id
    elif order_id:
        target_order_id = order_id
    else:
        target_order_id = '1290566' # القيمة الافتراضية الأولى
        
    try:
        order_id_int = int(target_order_id)
    except (ValueError, TypeError):
        order_id_int = 1290566

    export_format = request.GET.get('format', 'html')
    data = get_hr_order_details(order_id_int)
    
    context = {
        'order_id': order_id_int,
        'data': data,
    }

    # 2. التصدير الفوري لملف PDF رسمي عبر WeasyPrint
    if export_format == 'pdf':
        if not WEASYPRINT_AVAILABLE:
            return HttpResponse("مكتبة WeasyPrint غير مثبتة على السيرفر.", status=500)
            
        html_string = render_to_string('reports/order_report.html', context, request=request)
        pdf_file = HTML(string=html_string, base_url=request.build_absolute_uri('/')).write_pdf()
        
        response = HttpResponse(pdf_file, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="Order_{order_id_int}.pdf"'
        return response

    # 3. العرض التفاعلي على الشاشة (HTML)
    
   
    return render(request, 'hr_decisions/order_report.html', context)
    






# # your_app_name/views.py

# from django.shortcuts import render
# from django.http import HttpResponse
# connection = _reports_connection()
# import datetime

# def format_date_value(val):
#     """دالة مساعدة لتنسيق التواريخ بأمان"""
#     if isinstance(val, (_dt.date, _dt.datetime)):
#         return val.strftime('%Y-%m-%d')
#     return val if val else '-'

# def employee_performance_report(request, order_id=None):
#     """
#     دالة View لعرض وطباعة تقارير كفاية الأداء مع دعم id_order الديناميكي، سنة التقرير، والسنوات السابقة
#     """
#     search_query = request.GET.get('search', '').strip()
#     selected_grades = request.GET.getlist('grade')
#     selected_depts = request.GET.getlist('dept')
#     selected_mgals = request.GET.getlist('mgal')
    
#     # 1. التقاط سنة التقرير (افتراضي 2026) وحساب السنتين السابقتين تلقائياً
#     report_year = request.GET.get('year', '2026')
#     try:
#         report_year_int = int(report_year)
#     except (ValueError, TypeError):
#         report_year_int = 2026
        
#     prev_year_1 = report_year_int - 1  # سنة سابقة أولى
#     prev_year_2 = report_year_int - 2  # سنة سابقة ثانية

#     # 2. التقاط id_order ديناميكياً من الـ GET أو الرابط أو القيمة الافتراضية
#     get_order_id = request.GET.get('order_id')
#     if get_order_id:
#         target_order_id = get_order_id
#     elif order_id:
#         target_order_id = order_id
#     else:
#         target_order_id = '1290566'
        
#     try:
#         order_id_int = int(target_order_id)
#     except (ValueError, TypeError):
#         order_id_int = 1290566

#     if connection.connection:
#         connection.close()

#     base_query = """
#         SELECT * FROM human_r_ash.dbo.AN_reportsecretempdata
#         WHERE id_order = %s
#     """
#     params = [order_id_int]

#     if search_query:
#         base_query += " AND (CAST(Emptid AS CHAR) LIKE %s OR empname LIKE %s)"
#         params.extend([f"%{search_query}%", f"%{search_query}%"])

#     if selected_grades:
#         placeholders = ','.join(['%s'] * len(selected_grades))
#         base_query += f" AND (num_drga IN ({placeholders}))"
#         params.extend(selected_grades)

#     if selected_depts:
#         placeholders = ','.join(['%s'] * len(selected_depts))
#         base_query += f" AND (Departmenttt IN ({placeholders}))"
#         params.extend(selected_depts)

#     if selected_mgals:
#         placeholders = ','.join(['%s'] * len(selected_mgals))
#         base_query += f" AND (Num_Mgal IN ({placeholders}))"
#         params.extend(selected_mgals)

#     base_query += " ORDER BY mgal_order, draga_order, ordee_desc;"

#     employees_data = []
#     distinct_grades = {}
#     distinct_depts = set()
#     distinct_mgals = {}

#     with connection.cursor() as cursor:
#         cursor.execute(base_query, params)
#         columns = [col[0] for col in cursor.description]
        
#         for row in cursor.fetchall():
#             row_dict = dict(zip(columns, row))
            
#             # تنسيق التواريخ
#             row_dict['BIRTHDATE_fmt'] = format_date_value(row_dict.get('BIRTHDATE'))
#             row_dict['date1_fmt'] = format_date_value(row_dict.get('date1'))
#             row_dict['date2_fmt'] = format_date_value(row_dict.get('date2'))
#             row_dict['last_drga_fmt'] = format_date_value(row_dict.get('last_drga'))
            
#             # استخراج سنة تاريخ المؤهل فقط (ddd)
#             ddd_val = row_dict.get('ddd')
#             if isinstance(ddd_val, (_dt.date, _dt.datetime)):
#                 row_dict['ddd_year'] = str(ddd_val.year)
#             elif ddd_val:
#                 row_dict['ddd_year'] = str(ddd_val)[:4]
#             else:
#                 row_dict['ddd_year'] = ''
            
#             # جلب الجزاءات للموظف
#             emp_id = row_dict.get('Emptid')
#             sanctions_query = """
#                 SELECT reson, note, [desc], qrar_kind, q_number, date_q, emp_n, year
#                 FROM human_r_ash.dbo._gzaat2023
#                 WHERE emp_n = %s AND year = %s
#             """
#             cursor.execute(sanctions_query, [emp_id, report_year_int])
#             san_columns = [col[0] for col in cursor.description]
#             sanctions_list = []
#             for s_row in cursor.fetchall():
#                 s_dict = dict(zip(san_columns, s_row))
#                 s_dict['date_q_fmt'] = format_date_value(s_dict.get('date_q'))
#                 sanctions_list.append(s_dict)
            
#             row_dict['sanctions'] = sanctions_list
#             employees_data.append(row_dict)

#         # القيم المميزة للفلاتر
#         cursor.execute("""
#             SELECT DISTINCT num_drga, help_name_2, Departmenttt, Num_Mgal, help_name 
#             FROM human_r_ash.dbo.AN_reportsecretempdata 
#             WHERE id_order = %s
#         """, [order_id_int])
        
#         for g_row in cursor.fetchall():
#             drga_code = str(g_row[0]) if g_row[0] is not None else None
#             drga_name = g_row[1] or drga_code
#             if drga_code:
#                 distinct_grades[drga_code] = drga_name
                
#             if g_row[2]: 
#                 distinct_depts.add(g_row[2])
                
#             mgal_code = str(g_row[3]) if g_row[3] is not None else None
#             mgal_name = g_row[4] or mgal_code
#             if mgal_code:
#                 distinct_mgals[mgal_code] = mgal_name

#     context = {
#         'order_id': order_id_int,
#         'employees': employees_data,
#         'count': len(employees_data),
#         'distinct_grades': sorted(distinct_grades.items()),
#         'distinct_depts': sorted(list(distinct_depts)),
#         'distinct_mgals': sorted(distinct_mgals.items()),
#         's_search': search_query,
#         's_grade': selected_grades,
#         's_dept': selected_depts,
#         's_mgal': selected_mgals,
#         'report_year': report_year_int,
#         'prev_year_1': prev_year_1,
#         'prev_year_2': prev_year_2,
#     }

#     return render(request, 'hr_decisions/performance_report.html', context)


#==============================التقارير الدوريه==================

import datetime as _dt
import json

from django.core.cache import cache
connection = _reports_connection()
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import ReportSetting
from django.core.paginator import Paginator


DEFAULT_YEAR = 2026
DEFAULT_ORDER_ID = 1290566
MAX_PRINT = 1500          # أقصى عدد موظفين في الطلب الواحد
LISTS_CACHE_SECONDS = 60 * 60
SANCTIONS_CHUNK = 1000   # SQL Server يسمح بحوالي 2100 باراميتر فقط في الاستعلام
REPORTS_CHUNK = 1000     # لتجنب حدود البارامترات عند جلب التقارير السابقة


def format_date_value(val):
    """دالة مساعدة لتنسيق التواريخ بأمان"""
    if isinstance(val, (_dt.date, _dt.datetime)):
        return val.strftime('%Y-%m-%d')
    return val if val else '-'


def _to_int(value, default):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def _get_active_order_and_year():
    """جلب القرار والسنة النشطة من جدول الإعدادات المنفصل."""
    active_setting = ReportSetting.objects.filter(is_active=True).first()
    if active_setting:
        return active_setting.order_id, active_setting.order_year
    
    latest = ReportSetting.objects.order_by('-order_year', '-order_id').first()
    if latest:
        return latest.order_id, latest.order_year
        
    return DEFAULT_ORDER_ID, DEFAULT_YEAR


def _load_filter_lists(order_id_int):
    cache_key = f'perf_report_lists_v2_{order_id_int}'   # v2 حتى لا يُستخدم الكاش القديم
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    grades, depts, mgals, statuses = {}, set(), {}, set()
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT num_drga, help_name_2, Departmenttt, Num_Mgal, help_name, Stuts_Text
            FROM human_r_ash.dbo.AN_reportsecretempdata
            WHERE id_order = %s
        """, [order_id_int])
        for g_row in cursor.fetchall():
            drga_code = str(g_row[0]) if g_row[0] is not None else None
            if drga_code:
                grades[drga_code] = g_row[1] or drga_code
            if g_row[2]:
                depts.add(g_row[2])
            mgal_code = str(g_row[3]) if g_row[3] is not None else None
            if mgal_code:
                mgals[mgal_code] = g_row[4] or mgal_code
            if g_row[5]:
                statuses.add(g_row[5])

    result = {
        'distinct_grades': sorted(grades.items()),
        'distinct_depts': sorted(depts),
        'distinct_mgals': sorted(mgals.items()),
        'distinct_statuses': sorted(statuses),
    }
    cache.set(cache_key, result, LISTS_CACHE_SECONDS)
    return result

def _attach_sanctions(cursor, employees, report_year_int):
    """ملخص الجزاءات (من الـ View) + تفاصيل الجزاءات (من _gzaat2023)."""
    emp_ids = [e.get('Emptid') for e in employees if e.get('Emptid') is not None]

    by_emp = {}
    by_emp_summary = {}

    for i in range(0, len(emp_ids), SANCTIONS_CHUNK):
        chunk = emp_ids[i:i + SANCTIONS_CHUNK]
        placeholders = ','.join(['%s'] * len(chunk))

        cursor.execute(f"""
            SELECT year, emp_n, total_penalty_days, training_absence_text,
                   performance_rating, distinction_code
            FROM human_r_ash.dbo.AN_employee_sanctions_summary
            WHERE year = %s AND emp_n IN ({placeholders})
        """, [report_year_int, *chunk])
        cols = [c[0] for c in cursor.description]
        for row in cursor.fetchall():
            res = dict(zip(cols, row))
            by_emp_summary[str(res['emp_n']).strip()] = {
                'total_penalty_days': res.get('total_penalty_days') or 0,
                'training_absence_text': res.get('training_absence_text') or 'لا',
                'performance_rating': res.get('performance_rating') or '',
                'distinction_code': res.get('distinction_code') or '',
            }

        cursor.execute(f"""
            SELECT reson, note, [desc], qrar_kind, q_number, date_q, emp_n, year
            FROM human_r_ash.dbo._gzaat2023
            WHERE year = %s AND emp_n IN ({placeholders})
        """, [report_year_int, *chunk])
        s_cols = [c[0] for c in cursor.description]
        for s_row in cursor.fetchall():
            s = dict(zip(s_cols, s_row))
            s['date_q_fmt'] = format_date_value(s.get('date_q'))
            by_emp.setdefault(str(s['emp_n']).strip(), []).append(s)

    default_summary = {
        'total_penalty_days': 0,
        'training_absence_text': 'لا',
        'performance_rating': '',
        'distinction_code': '',
    }
    for e in employees:
        key = str(e.get('Emptid')).strip()
        e['sanctions'] = by_emp.get(key, [])
        e['sanction_summary'] = by_emp_summary.get(key, default_summary)
    
   






def _attach_last_two_reports(cursor, employees, report_year_int):
    """جلب آخر تقريرين لكل الموظفين دفعة واحدة باستخدام الدالة المخزنة الجديدة."""
    emp_ids = [e.get('Emptid') for e in employees if e.get('Emptid') is not None]
    if not emp_ids:
        return

    reports_map = {}

    for i in range(0, len(emp_ids), REPORTS_CHUNK):
        chunk = emp_ids[i:i + REPORTS_CHUNK]
        placeholders = ','.join(['%s'] * len(chunk))
        
        query = f"""
            SELECT emptid, Report_Previous, Report_Before_Previous
            FROM human_r_ash.dbo.Get_Report_secrit_Last2Years_new(%s)
            WHERE emptid IN ({placeholders})
        """
        
        cursor.execute(query, [report_year_int, *chunk])
        cols = [c[0] for c in cursor.description]
        
        for row in cursor.fetchall():
            r_dict = dict(zip(cols, row))
            reports_map[str(r_dict['emptid'])] = {
                'Report_Previous': r_dict.get('Report_Previous'),
                'Report_Before_Previous': r_dict.get('Report_Before_Previous')
            }

    for e in employees:
        emp_key = str(e.get('Emptid'))
        if emp_key in reports_map:
            e['Report_Previous'] = reports_map[emp_key].get('Report_Previous') or ''
            e['Report_Before_Previous'] = reports_map[emp_key].get('Report_Before_Previous') or ''
        else:
            e['Report_Previous'] = ''
            e['Report_Before_Previous'] = ''


def _format_employee(row):
    row['BIRTHDATE_fmt'] = format_date_value(row.get('BIRTHDATE'))
    row['date1_fmt'] = format_date_value(row.get('date1'))
    row['date2_fmt'] = format_date_value(row.get('date2'))
    row['last_drga_fmt'] = format_date_value(row.get('last_drga'))

    ddd_val = row.get('ddd')
    if isinstance(ddd_val, (_dt.date, _dt.datetime)):
        row['ddd_year'] = str(ddd_val.year)
    elif ddd_val:
        row['ddd_year'] = str(ddd_val)[:4]
    else:
        row['ddd_year'] = ''

    target_status = {558, 559, 560, 561, 562}
    emp_stus = row.get('Id_Stus')
    
    try:
        emp_stus_int = int(emp_stus) if emp_stus is not None else None
    except (ValueError, TypeError):
        emp_stus_int = None

    if emp_stus_int in target_status:
        prev_report = row.get('Report_Previous')
        if prev_report:
            if 'حكمى' in str(prev_report) or 'حكمي' in str(prev_report):
                row['is_hokay'] = True
                row['hokay_text'] = f"{prev_report} عن العام السابق"
            else:
                row['is_hokay'] = True
                row['hokay_text'] = f"{prev_report} حكمى عن العام السابق"
        else:
            row['is_hokay'] = True
            row['hokay_text'] = "حكمى عن العام السابق"
    else:
        row['is_hokay'] = False
        row['hokay_text'] = ""


@demo_sqlserver_safe
def employee_performance_report(request, order_id=None):
    """
    تقارير كفاية الأداء: جلب البيانات بناءً على القرار والسنة النشطة أو المحددة،
    مع تمرير خريطة السنوات والجزاءات وآخر تقريرين ونظام الـ Pagination.
    """
    active_order_id, active_year = _get_active_order_and_year()

    all_settings = ReportSetting.objects.all()
    years_orders_map = {item.order_year: item.order_id for item in all_settings}

    search_query = request.GET.get('search', '').strip()
    selected_grades = request.GET.getlist('grade')
    selected_depts = request.GET.getlist('dept')
    selected_mgals = request.GET.getlist('mgal')
    selected_statuses = request.GET.getlist('status')   # فلتر الحالة (Stuts_Text)

    report_year_int = _to_int(request.GET.get('year'), active_year)
    order_id_int = _to_int(
        request.GET.get('order_id') or order_id, active_order_id
    )

    has_filter = any([
        search_query, selected_grades, selected_depts, selected_mgals, selected_statuses
    ])
    searched = has_filter or request.GET.get('all') == '1'

    employees_data = []

    if searched:
        with connection.cursor() as cursor:
            query = """
                SELECT * FROM human_r_ash.dbo.AN_reportsecretempdata
                WHERE id_order = %s
            """
            params = [order_id_int]

            if search_query:
                query += " AND (CAST(Emptid AS VARCHAR(30)) LIKE %s OR empname LIKE %s)"
                params.extend([f"%{search_query}%", f"%{search_query}%"])

            if selected_grades:
                query += f" AND (num_drga IN ({','.join(['%s'] * len(selected_grades))}))"
                params.extend(selected_grades)

            if selected_depts:
                query += f" AND (Departmenttt IN ({','.join(['%s'] * len(selected_depts))}))"
                params.extend(selected_depts)

            if selected_mgals:
                query += f" AND (Num_Mgal IN ({','.join(['%s'] * len(selected_mgals))}))"
                params.extend(selected_mgals)

            if selected_statuses:
                query += f" AND (Stuts_Text IN ({','.join(['%s'] * len(selected_statuses))}))"
                params.extend(selected_statuses)

            query += " ORDER BY mgal_order, draga_order,Departmenttt, ordee_desc;"

            cursor.execute(query, params)
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            employees_data = [dict(zip(columns, r)) for r in rows]

            for row in employees_data:
                _format_employee(row)

            # ملخص الجزاءات (أيام الجزاءات + رمز التمييز) وتفاصيل الجزاءات
            _attach_sanctions(cursor, employees_data, report_year_int)

            # آخر تقريرين
            _attach_last_two_reports(cursor, employees_data, report_year_int)

    # الترقيم: 100 موظف في الصفحة
    paginator = Paginator(employees_data, 100)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # نص الفلاتر بدون رقم الصفحة، لاستخدامه في روابط الترقيم (يحفظ القيم المتعددة)
    qs = request.GET.copy()
    qs.pop('page', None)

    context = {
        'searched': searched,
        'order_id': order_id_int,
        'page_obj': page_obj,
        'employees': page_obj.object_list,
        'count': len(employees_data),
        'querystring': qs.urlencode(),
        's_search': search_query,
        's_grade': selected_grades,
        's_dept': selected_depts,
        's_mgal': selected_mgals,
        's_status': selected_statuses,
        'report_year': report_year_int,
        'prev_year_1': report_year_int - 1,
        'prev_year_2': report_year_int - 2,
        'years_orders_json': json.dumps(years_orders_map),
        **_load_filter_lists(order_id_int),   # يتضمن distinct_statuses
    }

    return render(request, 'hr_decisions/performance_report.html', context)

#==========================تقارير الاداره العليا=======================

def _load_top_management_filter_lists(order_id_int):
    """القوائم المنسدلة الخاصة بالإدارة العليا من الجدول الصحيح وتتخزن مؤقتاً."""
    cache_key = f'top_report_lists_{order_id_int}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    grades, depts, mgals = {}, set(), {}
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT num_drga, help_name_2, Departmenttt, Num_Mgal, help_name
            FROM human_r_ash.dbo.AN_reportsecretempdata
            WHERE id_order = %s
        """, [order_id_int])
        for g_row in cursor.fetchall():
            drga_code = str(g_row[0]) if g_row[0] is not None else None
            if drga_code:
                grades[drga_code] = g_row[1] or drga_code
            if g_row[2]:
                depts.add(g_row[2])
            mgal_code = str(g_row[3]) if g_row[3] is not None else None
            if mgal_code:
                mgals[mgal_code] = g_row[4] or mgal_code

    result = {
        'distinct_grades': sorted(grades.items()),
        'distinct_depts': sorted(depts),
        'distinct_mgals': sorted(mgals.items()),
    }
    cache.set(cache_key, result, LISTS_CACHE_SECONDS)
    return result




def _format_top_management_employee(row):
    """تنسيق تواريخ وبيانات نموذج الإدارة العليا"""
    row['BIRTHDATE_fmt'] = format_date_value(row.get('BIRTHDATE'))
    row['date1_fmt'] = format_date_value(row.get('date1'))     # تاريخ التعيين
    row['date2_fmt'] = format_date_value(row.get('date2'))     # تاريخ شغل الدرجة
    row['last_drga_fmt'] = format_date_value(row.get('last_drga'))  
    row['ddd_fmt'] = format_date_value(row.get('ddd'))         # تاريخ المؤهل الكامل (إن احتجته لاحقاً)
    
    # استخراج السنة فقط من تاريخ ddd
    ddd_val = row.get('ddd')
    if ddd_val and hasattr(ddd_val, 'year'):
        row['ddd_year'] = str(ddd_val.year)
    else:
        row['ddd_year'] = ''
        
    return row

from django.core.paginator import Paginator

@demo_sqlserver_safe
def top_management_performance_report(request, order_id=None):
    active_order_id, active_year = _get_active_order_and_year()

    all_settings = ReportSetting.objects.all()
    years_orders_map = {item.order_year: item.order_id for item in all_settings}

    search_query = request.GET.get('search', '').strip()
    selected_grades = request.GET.getlist('grade')
    selected_depts = request.GET.getlist('dept')
    selected_mgals = request.GET.getlist('mgal')

    report_year_int = _to_int(request.GET.get('year'), active_year)
    order_id_int = _to_int(
        request.GET.get('order_id') or order_id, active_order_id
    )

    has_filter = any([search_query, selected_grades, selected_depts, selected_mgals])
    searched = has_filter or request.GET.get('all') == '1'

    employees_data = []

    if searched:
        with connection.cursor() as cursor:
            # جلب كافة النتائج المطابقة بدون تقييد بـ MAX_PRINT القديم
            query = """
                SELECT * FROM human_r_ash.dbo.AN_reportsecretempdata
                WHERE id_order = %s
            """
            params = [order_id_int]

            if search_query:
                query += " AND (CAST(Emptid AS VARCHAR(30)) LIKE %s OR empname LIKE %s)"
                params.extend([f"%{search_query}%", f"%{search_query}%"])

            if selected_grades:
                query += f" AND (num_drga IN ({','.join(['%s'] * len(selected_grades))}))"
                params.extend(selected_grades)

            if selected_depts:
                query += f" AND (Departmenttt IN ({','.join(['%s'] * len(selected_depts))}))"
                params.extend(selected_depts)

            if selected_mgals:
                query += f" AND (Num_Mgal IN ({','.join(['%s'] * len(selected_mgals))}))"
                params.extend(selected_mgals)

            query += " ORDER BY Emptid;"

            cursor.execute(query, params)
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()  # جلب كل النتائج (مثل 1700 موظف)
            employees_data = [dict(zip(columns, r)) for r in rows]
            
            for row in employees_data:
                _format_top_management_employee(row)

    # تقسيم البيانات إلى صفحات (مثلاً 100 موظف في كل صفحة لضمان سرعة التحميل)
    paginator = Paginator(employees_data, 100) 
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    

    # جلب اسم رئيس مجلس الإدارة بناءً على القرار النشط أو المختارة
    active_setting_obj = ReportSetting.objects.filter(order_id=order_id_int).first()
    chairman_name = active_setting_obj.chairman if active_setting_obj else ""


    context = {
        'searched': searched,
        'order_id': order_id_int,
        'page_obj': page_obj,                   # ضروري جداً لظهور الـ Pagination
        'employees': page_obj.object_list,       # موظفي الصفحة الحالية فقط
        'count': len(employees_data),            # العدد الإجمالي (مثلاً 1700)
        'active_chairman': chairman_name, # تمرير اسم رئيس مجلس الإدارة للقالب
        's_search': search_query,
        's_grade': selected_grades,
        's_dept': selected_depts,
        's_mgal': selected_mgals,
        'report_year': report_year_int,
        'years_orders_json': json.dumps(years_orders_map),
        **_load_top_management_filter_lists(order_id_int),
    }

    return render(request, 'hr_decisions/top_management_report.html', context)
#=========================داله اعدادات التقارير الدوريه========================

def report_settings_view(request):
    """شاشة إدارة إعدادات التقارير (إضافة، تعديل، وتفعيل القرار النشط)"""
    edit_item = None
    edit_id = request.GET.get('edit')
    if edit_id:
        edit_item = ReportSetting.objects.filter(pk=edit_id).first()

    if request.method == 'POST':
        action = request.POST.get('action')
        
        if action in ['add', 'update']:
            order_id = request.POST.get('order_id')
            order_year = request.POST.get('order_year')
            is_active = True if request.POST.get('is_active') == 'on' else False
            chairman_name = request.POST.get('chairman', '').strip()
            person1_name = request.POST.get('person1', '').strip()
            person2_name = request.POST.get('person2', '').strip()
            
            if order_id and order_year:
                try:
                    if action == 'update':
                        # تحديث السجل الحالي
                        setting = get_object_or_404(ReportSetting, pk=order_id)
                        setting.order_year = int(order_year)
                        setting.is_active = is_active
                        setting.chairman = chairman_name
                        setting.person1 = person1_name
                        setting.person2 = person2_name
                        setting.save()
                        messages.success(request, 'تم تحديث القرار بنجاح.')
                    else:
                        # إضافة سجل جديد
                        ReportSetting.objects.update_or_create(
                            order_id=int(order_id),
                            defaults={
                                'order_year': int(order_year), 
                                'is_active': is_active,
                                'chairman': chairman_name,
                                'person1': person1_name,
                                'person2': person2_name
                            }
                        )
                        messages.success(request, 'تم حفظ القرار بنجاح.')
                except Exception as e:
                    messages.error(request, f'حدث خطأ أثناء الحفظ: {e}')
            else:
                messages.error(request, 'الرجاء إدخال رقم القرار وسنة التقرير بشكل صحيح.')
                
            return redirect('hr_decisions:report_settings')
            
        elif action == 'set_active':
            order_id = request.POST.get('order_id')
            setting = get_object_or_404(ReportSetting, pk=order_id)
            setting.is_active = True
            setting.save()
            messages.success(request, f'تم تعيين القرار رقم {order_id} كقرار نشط افتراضياً.')
            return redirect('hr_decisions:report_settings')
            
        elif action == 'delete':
            order_id = request.POST.get('order_id')
            ReportSetting.objects.filter(pk=order_id).delete()
            messages.success(request, 'تم حذف القرار بنجاح.')
            return redirect('hr_decisions:report_settings')

    settings_list = ReportSetting.objects.order_by('-order_year', '-order_id')
    
    context = {
        'settings_list': settings_list,
        'edit_item': edit_item, # تمرير القرار المراد تعديله للنموذج
    }
    return render(request, 'hr_decisions/report_settings.html', context)

  #============لتشغيل شاشه التقرير القابل للتعديل===================
def performance_report_editable(request):

 return render(request, 'hr_decisions/performance_report_editable.html')  


   #============لتشغيل شاشه التقرير الاداره العليا القابل للتعديل===================
# def top_management_performance_editable(request):
    
#  return render(request, 'hr_decisions/top_management_performance_editable.html')  
 

from django.utils import timezone
def top_management_performance_editable(request):
    active_order_id, active_year = _get_active_order_and_year()
    report_year = _to_int(request.GET.get('year'), active_year or timezone.localdate().year)

    # اسم رئيس مجلس الإدارة لكل سنة (للتبديل عند تغيير السنة في الصفحة)
    chairmen = {
        str(s.order_year): s.chairman
        for s in ReportSetting.objects.all() if s.chairman
    }

    chairman_name = chairmen.get(str(report_year))
    if not chairman_name:
        active_setting = ReportSetting.objects.filter(order_id=active_order_id).first()
        chairman_name = active_setting.chairman if active_setting else ''

    return render(request, 'hr_decisions/top_management_performance_editable.html', {
        'report_year': report_year,
        'active_chairman': chairman_name,
        'chairmen': chairmen,
    })


#===================================رصدالتقارير الدوريه========================


from django.http import JsonResponse
connection = _reports_connection()
from django.shortcuts import render
import json

def _load_parallel_filter_lists(order_id_int):
    grades, depts, mgals, statuses = {}, set(), {}, set()
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT num_drga, help_name_2, Departmenttt, Num_Mgal, help_name, Stuts_Text
            FROM human_r_ash.dbo.AN_reportsecretempdata
            WHERE id_order = %s
        """, [order_id_int])
        for g_row in cursor.fetchall():
            drga_code = str(g_row[0]) if g_row[0] is not None else None
            if drga_code:
                grades[drga_code] = g_row[1] or drga_code
            if g_row[2]:
                depts.add(g_row[2])
            mgal_code = str(g_row[3]) if g_row[3] is not None else None
            if mgal_code:
                mgals[mgal_code] = g_row[4] or mgal_code
            if g_row[5]:
                statuses.add(g_row[5])

    return {
        'distinct_grades': sorted(grades.items()),
        'distinct_depts': sorted(depts),
        'distinct_mgals': sorted(mgals.items()),
        'distinct_statuses': sorted(statuses),
    }

@demo_sqlserver_safe
def parallel_score_entry_view(request):
    active_order_id, active_year = _get_active_order_and_year()
    order_id_int = _to_int(request.GET.get('order_id'), active_order_id)
    
    if request.method == 'POST':
        try:
            body_unicode = request.body.decode('utf-8')
            data = json.loads(body_unicode)
            scores_data = data.get('scores', [])
            
            with connection.cursor() as cursor:
                for item in scores_data:
                    emp_id = item.get('emptid')
                    score = item.get('score')
                    type_code = item.get('type')
                    note = item.get('note', '').strip()
                    
                    score_val = float(score) if score != '' and score is not None else None
                    type_val = int(type_code) if type_code != '' and type_code is not None else None
                    note_val = note if note != '' else None
                    
                    cursor.execute("""
                        UPDATE human_r_ash.dbo.order_details
                        SET v_bouns = %s, type = %s, note = %s
                        WHERE id_order = %s AND id_emp = %s
                    """, [score_val, type_val, note_val, order_id_int, emp_id])
                    
            return JsonResponse({'status': 'success', 'message': 'تم حفظ وتحديث التقديرات والملاحظات في الجدول الأساسي بنجاح!'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    # استقبال الفلاتر وطريقة الترتيب ونوع العرض (الكل / المرصود / غير المرصود)
    search_query = request.GET.get('search', '').strip()
    selected_grades = request.GET.getlist('grade')
    selected_depts = request.GET.getlist('dept')
    selected_mgals = request.GET.getlist('mgal')
    selected_statuses = request.GET.getlist('status')
    sort_by = request.GET.get('sort', 'default')
    entry_filter = request.GET.get('entry_filter', 'all') # all, recorded, unrecorded

    has_filter = any([search_query, selected_grades, selected_depts, selected_mgals, selected_statuses])
    searched = has_filter or request.GET.get('all') == '1'

    employees = []
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT id_help, help_name 
            FROM human_r_ash.dbo.help_all
            WHERE catogry = 15
            ORDER BY id_help
        """)
        rating_types = [{'code': row[0], 'name': row[1]} for row in cursor.fetchall()]

        if searched:
            query = """
                SELECT e.Emptid, e.empname, e.Jop_Name, e.Departmenttt, e.help_name, e.help_name_2, e.Stuts_Text,
                       od.v_bouns, od.type as type_code, od.note
                FROM human_r_ash.dbo.AN_reportsecretempdata e
                LEFT JOIN human_r_ash.dbo.order_details od ON e.id_order = od.id_order AND e.Emptid = od.id_emp
                WHERE e.id_order = %s
            """
            params = [order_id_int]

            if search_query:
                query += " AND (CAST(e.Emptid AS VARCHAR(30)) LIKE %s OR e.empname LIKE %s)"
                params.extend([f"%{search_query}%", f"%{search_query}%"])

            if selected_grades:
                query += f" AND (e.num_drga IN ({','.join(['%s'] * len(selected_grades))}))"
                params.extend(selected_grades)

            if selected_depts:
                query += f" AND (e.Departmenttt IN ({','.join(['%s'] * len(selected_depts))}))"
                params.extend(selected_depts)

            if selected_mgals:
                query += f" AND (e.Num_Mgal IN ({','.join(['%s'] * len(selected_mgals))}))"
                params.extend(selected_mgals)

            if selected_statuses:
                query += f" AND (e.Stuts_Text IN ({','.join(['%s'] * len(selected_statuses))}))"
                params.extend(selected_statuses)

            # فلترة حالة الرصد (المرصود / الغير مرصود) على مستوى قاعدة البيانات لسرعة الأداء
            if entry_filter == 'recorded':
                query += " AND od.v_bouns IS NOT NULL"
            elif entry_filter == 'unrecorded':
                query += " AND od.v_bouns IS NULL"

            # الترتيب
            if sort_by == 'name':
                query += " ORDER BY e.empname ASC;"
            elif sort_by == 'code':
                query += " ORDER BY e.Emptid ASC;"
            else:
                query += " ORDER BY e.mgal_order, e.draga_order, e.Departmenttt;"

            cursor.execute(query, params)
            columns = [col[0] for col in cursor.description]
            employees = [dict(zip(columns, r)) for r in cursor.fetchall()]

    qs = request.GET.copy()
    qs.pop('page', None)

    context = {
        'searched': searched,
        'employees': employees,
        'order_id': order_id_int,
        'rating_types': rating_types,
        's_search': search_query,
        's_grade': selected_grades,
        's_dept': selected_depts,
        's_mgal': selected_mgals,
        's_status': selected_statuses,
        's_sort': sort_by,
        's_entry_filter': entry_filter,
        'querystring': qs.urlencode(),
        **_load_parallel_filter_lists(order_id_int),
    }
    return render(request, 'hr_decisions/parallel_score_entry.html', context)


##=================================كشوفات الرصد============================== 

from django.contrib.auth.decorators import login_required
connection = _reports_connection()
from django.shortcuts import render
 
# يعتمد على الدوال الموجودة عندك في نفس الملف:
# _get_active_order_and_year, _to_int, _load_parallel_filter_lists
 
 
@login_required
@demo_sqlserver_safe
def parallel_score_report_view(request):
    """كشف رصد التقارير للطباعة: تجميع (الجهة ← المجال ← الدرجة)
    بنفس فلاتر شاشة الإدخال + فلتر التقدير."""
    active_order_id, active_year = _get_active_order_and_year()
    order_id_int = _to_int(request.GET.get('order_id'), active_order_id)
 
    search_query = request.GET.get('search', '').strip()
    selected_grades = request.GET.getlist('grade')
    selected_depts = request.GET.getlist('dept')
    selected_mgals = request.GET.getlist('mgal')
    selected_statuses = request.GET.getlist('status')
    selected_ratings = request.GET.getlist('rating')      # كود التقدير أو none (بدون تقدير)
    sort_by = request.GET.get('sort', 'default')          # الترتيب داخل كل مجموعة
    entry_filter = request.GET.get('entry_filter', 'all')  # all, recorded, unrecorded
 
    has_filter = any([search_query, selected_grades, selected_depts,
                      selected_mgals, selected_statuses, selected_ratings])
    searched = has_filter or request.GET.get('all') == '1'
 
    employees = []
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT id_help, help_name
            FROM human_r_ash.dbo.help_all
            WHERE catogry = 15
            ORDER BY id_help
        """)
        rating_types = [{'code': row[0], 'name': row[1]} for row in cursor.fetchall()]
 
        if searched:
            query = """
                SELECT e.Emptid, e.empname, e.Departmenttt, e.help_name, e.help_name_2,
                       od.v_bouns, od.note, h.help_name AS rating_name
                FROM human_r_ash.dbo.AN_reportsecretempdata e
                LEFT JOIN human_r_ash.dbo.order_details od
                       ON e.id_order = od.id_order AND e.Emptid = od.id_emp
                LEFT JOIN human_r_ash.dbo.help_all h
                       ON h.id_help = od.type AND h.catogry = 15
                WHERE e.id_order = %s
            """
            params = [order_id_int]
 
            if search_query:
                query += " AND (CAST(e.Emptid AS VARCHAR(30)) LIKE %s OR e.empname LIKE %s)"
                params.extend([f"%{search_query}%"] * 2)
 
            for col, vals in (('e.num_drga', selected_grades),
                              ('e.Departmenttt', selected_depts),
                              ('e.Num_Mgal', selected_mgals),
                              ('e.Stuts_Text', selected_statuses)):
                if vals:
                    query += f" AND {col} IN ({','.join(['%s'] * len(vals))})"
                    params.extend(vals)
 
            # فلتر التقدير (يدعم اختيار "بدون تقدير" مع تقديرات أخرى)
            if selected_ratings:
                codes = [int(r) for r in selected_ratings if r.isdigit()]
                conds = []
                if codes:
                    conds.append(f"od.type IN ({','.join(['%s'] * len(codes))})")
                    params.extend(codes)
                if 'none' in selected_ratings:
                    conds.append("od.type IS NULL")
                if conds:
                    query += " AND (" + " OR ".join(conds) + ")"
 
            if entry_filter == 'recorded':
                query += " AND od.v_bouns IS NOT NULL"
            elif entry_filter == 'unrecorded':
                query += " AND od.v_bouns IS NULL"
 
            # الترتيب لازم يبقى متتالياً حسب (الجهة ← المجال ← الدرجة) ليعمل التجميع في القالب
            dept_order = "e.Departmenttt"   # غيّره لعمود ترتيب الجهات لو عندك (مثل dept_order)
            within = {'name': 'e.empname', 'code': 'e.Emptid'}.get(sort_by, 'e.Emptid')
            query += f" ORDER BY {dept_order}, e.mgal_order, e.draga_order, {within}"
 
            cursor.execute(query, params)
            columns = [c[0] for c in cursor.description]
            employees = [dict(zip(columns, r)) for r in cursor.fetchall()]
 
    context = {
        'searched': searched,
        'employees': employees,
        'order_id': order_id_int,
        'rating_types': rating_types,
        's_search': search_query,
        's_grade': selected_grades,
        's_dept': selected_depts,
        's_mgal': selected_mgals,
        's_status': selected_statuses,
        's_rating': selected_ratings,
        's_sort': sort_by,
        's_entry_filter': entry_filter,
        'querystring': request.GET.urlencode(),
        **_load_parallel_filter_lists(order_id_int),
    }
    return render(request, 'hr_decisions/parallel_score_report.html', context)
    


@login_required
@demo_sqlserver_safe
def monthly_budget_report(request):
    # 1. المعاملات والفلاتر
    selected_month = request.GET.get('month', datetime.now().strftime('%Y-%m'))
    selected_sector = request.GET.get('sector', '')
    selected_department = request.GET.get('department', '')
    selected_mgal = request.GET.get('mgal', '')
    selected_grade = request.GET.get('grade', '')

    # 2. القوائم الثابتة للترتيب
    MGAL_ORDER = ["هندسي", "علوم و رياضه", "مالي", "تنميه اداريه", "فني", "مكتبي", "حرفي", "خدمات معاونه"]
    DRGA_ORDER = ["الممتازة", "العالية", "مدير عام", "كبير", "الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة"]
    
    REPORT_COLUMNS = [
        {'code': 0,     'name': 'رئاسة مجلس الإدارة'}, 
        {'code': 239,  'name': 'قطاع ابو قير'},
        {'code': 242,  'name': 'مشروع ابو قير'},
        {'code': 240,  'name': 'السيوف'},
        {'code': 241,  'name': 'سيدى كرير'},
        {'code': 243,  'name': 'مشروع المديول'},
        {'code': 238,  'name': 'مطروح'},
        {'code': 264,  'name': 'قطاعات ش . فنية'},
        {'code': 637,  'name': 'قطاعات شئون ادارية وافراد'},
        {'code': 9356, 'name': 'قطاعات ش .مالية'},
        {'code': 258,  'name': 'القطاع القانونى'},
        {'code': 13747,'name': 'قطاعات الانتاج'},
        {'code': 236,  'name': 'كرموز'},
        {'code': 247,  'name': 'قطاع التفتيش و الجودة'},
        {'code': 269,  'name': 'قطاع المتابعة'},
    ]

    # 3. بناء جملة الفلترة
    filters = []
    params = []
    if selected_sector:
        filters.append("Sector_Text = %s")
        params.append(selected_sector)
    if selected_department:
        filters.append("Department_Text = %s")
        params.append(selected_department)
    if selected_mgal:
        filters.append("Num_Mgal_Text = %s")
        params.append(selected_mgal)
    if selected_grade:
        filters.append("current_grade = %s")
        params.append(selected_grade)

    filter_sql = " AND ".join(filters) if filters else "1=1"

    # 4. الاستعلامات
    with connection.cursor() as cursor:
        cursor.execute(f"""
            SELECT 
                Num_Mgal_Text, current_grade, Department, kind_Text, current_status, COUNT(*) 
            FROM current_employee_status 
            WHERE {filter_sql}
            GROUP BY Num_Mgal_Text, current_grade, Department, kind_Text, current_status
        """, params)
        raw_data = cursor.fetchall()

        cursor.execute("SELECT DISTINCT Sector_Text FROM current_employee_status WHERE Sector_Text IS NOT NULL ORDER BY 1")
        sectors = [r[0] for r in cursor.fetchall()]
        cursor.execute("SELECT DISTINCT Department_Text FROM current_employee_status WHERE Department_Text IS NOT NULL ORDER BY 1")
        departments = [r[0] for r in cursor.fetchall()]

    # 5. معالجة البيانات
    rep0_matrix = {m: {g: {'m': 0, 'f': 0} for g in DRGA_ORDER} for m in MGAL_ORDER}
    rep1_matrix = {m: {g: {c['code']: {'m': 0, 'f': 0} for c in REPORT_COLUMNS} for g in DRGA_ORDER} for m in MGAL_ORDER}
    rep2_matrix = {m: {c['code']: {'m': 0, 'f': 0} for c in REPORT_COLUMNS} for m in MGAL_ORDER}
    rep1_net = {m: {g: {'m': 0, 'f': 0} for g in DRGA_ORDER} for m in MGAL_ORDER}
    net_statuses = ['بالخدمة', 'بالعمل']

    for mgal, grade, dept_id, gender, status, count in raw_data:
        if mgal in MGAL_ORDER and grade in DRGA_ORDER:
            # التقرير 0
            if gender == 'ذكر': rep0_matrix[mgal][grade]['m'] += count
            else: rep0_matrix[mgal][grade]['f'] += count
            
            # التقرير 1 والتقرير 2
            if any(c['code'] == dept_id for c in REPORT_COLUMNS):
                if gender == 'ذكر':
                    rep1_matrix[mgal][grade][dept_id]['m'] += count
                    rep2_matrix[mgal][dept_id]['m'] += count
                else:
                    rep1_matrix[mgal][grade][dept_id]['f'] += count
                    rep2_matrix[mgal][dept_id]['f'] += count
            
            # صافي العمالة
            if status in net_statuses:
                if gender == 'ذكر': rep1_net[mgal][grade]['m'] += count
                else: rep1_net[mgal][grade]['f'] += count

    # تجهيز التقرير 0
    report_rows = []
    for m in MGAL_ORDER:
        grades_data = [rep0_matrix[m][g] for g in DRGA_ORDER]
        total_m = sum(g['m'] for g in grades_data)
        total_f = sum(g['f'] for g in grades_data)
        report_rows.append({'mgal': m, 'grades_data': grades_data, 'total_m': total_m, 'total_f': total_f, 'total': total_m + total_f})

    grade_totals = []
    for g in DRGA_ORDER:
        m = sum(rep0_matrix[mgal][g]['m'] for mgal in MGAL_ORDER)
        f = sum(rep0_matrix[mgal][g]['f'] for mgal in MGAL_ORDER)
        grade_totals.append({'m': m, 'f': f, 'total': m + f})

    # تجهيز التقرير 1
    report1 = []
    for m in MGAL_ORDER:
        for g in DRGA_ORDER:
            cols, row_gen_m, row_gen_f = [], 0, 0
            for c in REPORT_COLUMNS:
                d = rep1_matrix[m][g][c['code']]
                cols.append({'m': d['m'], 'f': d['f'], 'total': d['m'] + d['f']})
                row_gen_m += d['m'] ; row_gen_f += d['f']
            if row_gen_m + row_gen_f > 0:
                report1.append({
                    'mgal_text': m, 'drga_text': g, 'cols_data': cols,
                    'total_general': {'male': row_gen_m, 'female': row_gen_f, 'total': row_gen_m + row_gen_f},
                    'net_work': {'male': rep1_net[m][g]['m'], 'female': rep1_net[m][g]['f'], 'total': rep1_net[m][g]['m'] + rep1_net[m][g]['f']}
                })

    # تجهيز التقرير 2 (جديد)
    report2 = []
    for m in MGAL_ORDER:
        cols, row_gen_m, row_gen_f = [], 0, 0
        m_net_m = sum(rep1_net[m][g]['m'] for g in DRGA_ORDER)
        m_net_f = sum(rep1_net[m][g]['f'] for g in DRGA_ORDER)
        for c in REPORT_COLUMNS:
            d = rep2_matrix[m][c['code']]
            cols.append({'m': d['m'], 'f': d['f'], 'total': d['m'] + d['f']})
            row_gen_m += d['m'] ; row_gen_f += d['f']
        report2.append({
            'mgal_text': m, 'cols_data': cols,
            'total_general': {'male': row_gen_m, 'female': row_gen_f, 'total': row_gen_m + row_gen_f},
            'net_work': {'male': m_net_m, 'female': m_net_f, 'total': m_net_m + m_net_f}
        })

    report1_totals = [{'m': sum(r['cols_data'][i]['m'] for r in report1), 'f': sum(r['cols_data'][i]['f'] for r in report1), 'total': sum(r['cols_data'][i]['total'] for r in report1)} for i in range(len(REPORT_COLUMNS))]
    report2_totals = [{'m': sum(r['cols_data'][i]['m'] for r in report2), 'f': sum(r['cols_data'][i]['f'] for r in report2), 'total': sum(r['cols_data'][i]['total'] for r in report2)} for i in range(len(REPORT_COLUMNS))]
    

    

     
    context = {
        'selected_month': selected_month, 'selected_sector': selected_sector, 'selected_department': selected_department,
        'selected_mgal': selected_mgal, 'selected_grade': selected_grade,
        'sectors': sectors, 'departments': departments, 'mgals': MGAL_ORDER, 'grades': DRGA_ORDER,
        'report_columns': REPORT_COLUMNS, 'report_rows': report_rows, 'grade_totals_list': grade_totals,
        'report1': report1, 'report1_totals': report1_totals, 'report2': report2, 'report2_totals': report2_totals,
        'grand_total_male': sum(t['m'] for t in grade_totals), 'grand_total_female': sum(t['f'] for t in grade_totals),
        'grand_total': sum(t['total'] for t in grade_totals),
    }
    return render(request, 'hr_decisions/monthly_budget_report.html', context)

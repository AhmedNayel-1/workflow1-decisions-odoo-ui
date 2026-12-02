from django import forms
from docmanag.models import OrderDetails

class ExecutionForm(forms.ModelForm):
    linked_order = forms.ModelChoiceField(
        queryset=OrderDetails.objects.none(),
        required=False,
        label="القرار الأصلي (للتراجع/العودة)"
    )

    class Meta:
        model = OrderDetails
        fields = '__all__'
        exclude = ['id', 'idorder_details', 'emptid', 'responsible_user']  # القديمة
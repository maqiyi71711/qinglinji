from django import forms
from django.utils import timezone
from .models import Order


class ReservationForm(forms.ModelForm):
    remark = forms.CharField(label="备注", required=False, max_length=1000,
                             widget=forms.Textarea(attrs={"rows": 4}))

    class Meta:
        model = Order
        fields = ("meetup_location", "meetup_time", "remark")
        widgets = {"meetup_time": forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})}
        error_messages = {
            "meetup_location": {"required": "请填写面交地点。", "max_length": "面交地点不能超过 100 字。"},
            "meetup_time": {"required": "请选择面交时间。", "invalid": "请输入有效的面交时间。"},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["meetup_time"].help_text = "北京时间（Asia/Shanghai），请选择未来时间。"
        self.fields["remark"].help_text = "选填，最多 1000 字。"
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-control"
            field.widget.attrs["aria-describedby"] = f"{name}_help {name}_errors"

    def clean_meetup_time(self):
        value = self.cleaned_data["meetup_time"]
        if value <= timezone.now():
            raise forms.ValidationError("面交时间必须晚于当前时间。")
        return value

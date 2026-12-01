from django import forms


class MessageForm(forms.Form):
    content = forms.CharField(min_length=1, max_length=1000, strip=True, label="消息",
                              widget=forms.Textarea(attrs={"rows": 3, "class": "form-control", "maxlength": 1000}))
    client_id = forms.UUIDField(widget=forms.HiddenInput())

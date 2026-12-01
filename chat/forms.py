from django import forms


class MessageForm(forms.Form):
    content = forms.CharField(required=False, max_length=1000, strip=True, label="消息",
                              widget=forms.Textarea(attrs={"rows": 3, "class": "form-control", "maxlength": 1000}))
    client_id = forms.UUIDField(widget=forms.HiddenInput())
    image = forms.FileField(required=False, label='聊天图片', widget=forms.FileInput(attrs={
        'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp', 'data-chat-image-input': ''}))

    def clean(self):
        data = super().clean()
        if not data.get('content') and not data.get('image'):
            raise forms.ValidationError('请输入文字或选择一张图片。')
        return data

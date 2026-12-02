import re

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

from loans.templatetags.money import to_ascii_digits

from .models import Purchase


class SignupForm(UserCreationForm):
    email = forms.EmailField(label=_('Email'), help_text=_('Used only to reach you about your checks and payments.'))

    class Meta:
        model = User
        fields = ['username', 'email']
        labels = {'username': _('Username')}
        help_texts = {'username': _('Letters, digits and @ . + - _ only. You sign in with this.')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].label = _('Password')
        self.fields['password1'].help_text = _('At least 8 characters, not only digits, and not a common password.')
        self.fields['password2'].label = _('Password again')
        self.fields['password2'].help_text = ''
        for name, field in self.fields.items():
            field.widget.attrs.pop('autofocus', None)
        self.fields['username'].widget.attrs['autocomplete'] = 'username'
        self.fields['email'].widget.attrs['autocomplete'] = 'email'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_('An account with this email already exists. Sign in instead.'))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class BkashPaymentForm(forms.Form):
    sender_number = forms.CharField(
        label=_('Your bKash number'), max_length=20,
        help_text=_('The number you sent the money from, for example 01712345678.'),
        widget=forms.TextInput(attrs={'inputmode': 'tel', 'autocomplete': 'tel'}))
    trx_id = forms.CharField(
        label=_('Transaction ID (TrxID)'), max_length=20,
        help_text=_('In the bKash message, after “TrxID”. Ten letters and digits.'),
        widget=forms.TextInput(attrs={'autocapitalize': 'characters', 'spellcheck': 'false'}))

    def clean_sender_number(self):
        n = re.sub(r'[\s\-]', '', to_ascii_digits(self.cleaned_data['sender_number']))
        n = re.sub(r'^(\+?88)', '', n)
        if not re.fullmatch(r'01[3-9]\d{8}', n):
            raise forms.ValidationError(_('Enter an 11-digit Bangladeshi mobile number starting with 01.'))
        return n

    def clean_trx_id(self):
        t = re.sub(r'\s', '', to_ascii_digits(self.cleaned_data['trx_id'])).upper()
        if not re.fullmatch(r'[A-Z0-9]{8,12}', t):
            raise forms.ValidationError(_('A transaction ID is 8 to 12 letters and digits, like 9BH4K2LQ7D.'))
        if Purchase.objects.filter(trx_id=t).exists():
            raise forms.ValidationError(_('This transaction ID has already been sent.'))
        return t

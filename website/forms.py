import json
from functools import lru_cache
from pathlib import Path

from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import get_language, gettext_lazy as _
import phonenumbers
from babel import Locale

from .models import AdminProfile, MemberProfile
from .roles import (
    ACCOUNTANT,
    IT_TECHNICIAN,
    MANAGING_DIRECTOR,
    SECRETARY,
    STAFF_ROLES,
    VICE_CHAIR,
)


RWANDA_LOCATION_DATA = (
    Path(__file__).parent
    / 'static'
    / 'website'
    / 'data'
    / 'rwanda-geo-data.json'
)


@lru_cache(maxsize=1)
def rwanda_location_data():
    with RWANDA_LOCATION_DATA.open(encoding='utf-8') as location_file:
        return json.load(location_file)


def country_calling_code_choices():
    locale = Locale.parse(get_language() or 'en')
    region_codes = {
        region: calling_code
        for calling_code, regions in phonenumbers.COUNTRY_CODE_TO_REGION_CODE.items()
        for region in regions
        if region != '001'
    }
    country_names = locale.territories
    custom_country_names = {
        'AC': _('Ascension Island'),
        'TA': _('Tristan da Cunha'),
        'XK': _('Kosovo'),
    }
    return [
        (
            region,
            f'{custom_country_names.get(region, country_names.get(region, region))} (+{calling_code})',
        )
        for region, calling_code in sorted(
            region_codes.items(),
            key=lambda item: custom_country_names.get(
                item[0],
                country_names.get(item[0], item[0]),
            ),
        )
    ]


class MemberLoginForm(AuthenticationForm):
    username = forms.EmailField(
        label=_('Email'),
        widget=forms.EmailInput(attrs={'autocomplete': 'email', 'autofocus': True}),
    )


class StaffLoginForm(MemberLoginForm):
    role = forms.ChoiceField(
        label=_('Staff role'),
        choices=(
            (IT_TECHNICIAN, _('IT Technician')),
            (ACCOUNTANT, _('Accountant')),
            (MANAGING_DIRECTOR, _('Managing Director (MD)')),
            (VICE_CHAIR, _('Vice Chair (VC)')),
            (SECRETARY, _('Secretary')),
        ),
    )
    field_order = ('role', 'username', 'password')

    def clean(self):
        email = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')
        selected_role = self.cleaned_data.get('role')
        if email and password:
            matching_usernames = list(
                get_user_model()
                .objects.filter(email__iexact=email)
                .values_list('username', flat=True)[:2]
            )
            if len(matching_usernames) > 1:
                raise self.get_invalid_login_error()
            username = matching_usernames[0] if matching_usernames else email
            self.user_cache = authenticate(
                self.request,
                username=username,
                password=password,
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)
            if not self.user_cache.is_superuser:
                assigned_roles = set(
                    self.user_cache.groups.filter(name__in=STAFF_ROLES)
                    .values_list('name', flat=True)
                )
                if assigned_roles != {selected_role}:
                    raise forms.ValidationError(
                        _('Your account is not assigned exclusively to the selected staff role.'),
                        code='staff_role_mismatch',
                    )
        return self.cleaned_data

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise forms.ValidationError(
                _('This account does not have staff login access.'),
                code='staff_access_required',
            )


class AdminProfileForm(forms.ModelForm):
    photo = forms.ImageField(
        label=_('Profile photo'),
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*'}),
    )

    class Meta:
        model = AdminProfile
        fields = ('photo',)


class RegistrationForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, label=_('First name'))
    last_name = forms.CharField(max_length=150, label=_('Last name'))
    email = forms.EmailField(max_length=150, required=True)
    sex = forms.ChoiceField(
        label=_('Sex / Igitsina'),
        choices=MemberProfile.Sex.choices,
    )
    date_of_birth = forms.DateField(
        label=_('Birth date'),
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    company_position = forms.CharField(
        label=_('Position in company'),
        max_length=150,
        required=False,
    )
    country = forms.ChoiceField(
        label=_('Country'),
        choices=(('', _('Select a country')), ('Rwanda', _('Rwanda'))),
        initial='Rwanda',
        widget=forms.Select(attrs={'data-location-level': 'country'}),
    )
    province = forms.ChoiceField(
        label=_('Province'),
        choices=(),
        widget=forms.Select(attrs={'data-location-level': 'province'}),
    )
    district = forms.ChoiceField(
        label=_('District'),
        choices=(),
        widget=forms.Select(attrs={'data-location-level': 'district'}),
    )
    sector = forms.ChoiceField(
        label=_('Sector'),
        choices=(),
        widget=forms.Select(attrs={'data-location-level': 'sector'}),
    )
    cell = forms.ChoiceField(
        label=_('Cell'),
        choices=(),
        widget=forms.Select(attrs={'data-location-level': 'cell'}),
    )
    village = forms.ChoiceField(
        label=_('Village'),
        choices=(),
        widget=forms.Select(attrs={'data-location-level': 'village'}),
    )
    phone_country_code = forms.ChoiceField(
        label=_('Country calling code'),
        choices=country_calling_code_choices,
        initial='RW',
        widget=forms.Select(attrs={'autocomplete': 'country'}),
    )
    phone_number = forms.CharField(
        label=_('Phone number'),
        max_length=20,
        widget=forms.TelInput(
            attrs={'autocomplete': 'tel-national', 'placeholder': _('e.g. 0788 123 456')}
        ),
        help_text=_('Enter the number without the country code.'),
    )
    photo = forms.ImageField(
        label=_('Photo'),
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*'}),
    )
    password1 = forms.CharField(
        label=_('Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label=_('Password confirmation'),
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )

    class Meta:
        model = get_user_model()
        fields = ('first_name', 'last_name', 'email')
        widgets = {
            'first_name': forms.TextInput(attrs={'autocomplete': 'given-name'}),
            'last_name': forms.TextInput(attrs={'autocomplete': 'family-name'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        location_data = rwanda_location_data()

        def selected_value(field_name):
            if self.is_bound:
                return self.data.get(field_name, '')
            return self.initial.get(field_name, self.fields[field_name].initial or '')

        country = selected_value('country')
        province = selected_value('province')
        district = selected_value('district')
        sector = selected_value('sector')
        cell = selected_value('cell')

        provinces = sorted(location_data) if country == 'Rwanda' else []
        districts = sorted(location_data.get(province, {})) if province in location_data else []
        sectors = (
            sorted(location_data.get(province, {}).get(district, {}))
            if district in location_data.get(province, {})
            else []
        )
        sector_cells = (
            location_data
            .get(province, {})
            .get(district, {})
            .get(sector, {})
        )
        cells = sorted(sector_cells)
        villages = sorted(sector_cells.get(cell, []))

        options = {
            'province': (_('Select a province'), provinces),
            'district': (_('Select a district'), districts),
            'sector': (_('Select a sector'), sectors),
            'cell': (_('Select a cell'), cells),
            'village': (_('Select a village'), villages),
        }
        selected = {
            'province': province,
            'district': district,
            'sector': sector,
            'cell': cell,
            'village': selected_value('village'),
        }
        for field_name, (placeholder, values) in options.items():
            field = self.fields[field_name]
            field.choices = [('', placeholder)] + [(value, value) for value in values]
            field.widget.attrs['disabled'] = not values
            if selected[field_name] in values:
                field.initial = selected[field_name]

    def clean_email(self):
        email = self.cleaned_data['email']
        User = get_user_model()
        if User.objects.filter(
            Q(email__iexact=email) | Q(username__iexact=email)
        ).exists():
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def clean_phone_number(self):
        phone_number = self.cleaned_data['phone_number']
        region = self.cleaned_data.get('phone_country_code')
        if not region:
            return phone_number
        try:
            parsed_number = phonenumbers.parse(phone_number, region)
        except phonenumbers.NumberParseException:
            raise forms.ValidationError(
                _('Enter a valid phone number for the selected country.')
            )
        if not phonenumbers.is_valid_number_for_region(parsed_number, region):
            raise forms.ValidationError(
                _('Enter a valid phone number for the selected country.')
            )
        return phonenumbers.format_number(
            parsed_number,
            phonenumbers.PhoneNumberFormat.E164,
        )

    def clean_date_of_birth(self):
        date_of_birth = self.cleaned_data['date_of_birth']
        if date_of_birth > timezone.localdate():
            raise forms.ValidationError(_('Birth date cannot be in the future.'))
        return date_of_birth

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', _('The two password fields did not match.'))

        if password1:
            user = self.instance
            user.username = cleaned_data.get('email', '')
            user.first_name = cleaned_data.get('first_name', '')
            user.last_name = cleaned_data.get('last_name', '')
            try:
                password_validation.validate_password(password1, user)
            except ValidationError as error:
                self.add_error('password1', error)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['email']
        user.is_active = False
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
            MemberProfile.objects.create(
                user=user,
                sex=self.cleaned_data['sex'],
                date_of_birth=self.cleaned_data['date_of_birth'],
                company_position=self.cleaned_data['company_position'],
                phone_number=self.cleaned_data['phone_number'],
                country=self.cleaned_data['country'],
                province=self.cleaned_data['province'],
                district=self.cleaned_data['district'],
                sector=self.cleaned_data['sector'],
                cell=self.cleaned_data['cell'],
                village=self.cleaned_data['village'],
                photo=self.cleaned_data['photo'],
            )
        return user

"""Formularios del panel de moderación (/moderar/)."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.utils.text import slugify

from .models import BankAccount, CryptoWallet, Market, Payment, Raffle, SiteConfiguration, allowed_markets

User = get_user_model()

DT_WIDGET = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


class StaffLoginForm(AuthenticationForm):
    """Solo deja entrar a personal con acceso a ESTE panel (sin decir nada del otro mercado)."""

    def __init__(self, *args, market=Market.CHILE, **kwargs):
        super().__init__(*args, **kwargs)
        self.market = market

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if self.market not in allowed_markets(user):
            raise forms.ValidationError("Esta cuenta no tiene acceso a este panel.", code="no_access")


class RaffleForm(forms.ModelForm):
    """Formulario de rifa; muestra solo los campos del mercado del panel (Chile: CLP y cuentas; USDT: USDT y wallets)."""

    class Meta:
        model = Raffle
        fields = [
            "name", "slug", "description", "image", "organizer_name", "bank_accounts", "wallets",
            "price_clp", "price_usdt", "total_tickets", "status", "draw_date",
        ]
        widgets = {
            "bank_accounts": forms.CheckboxSelectMultiple,
            "wallets": forms.CheckboxSelectMultiple,
            "description": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {"slug": "Dirección de la rifa (se genera sola si lo dejas vacío)."}

    def __init__(self, *args, market=Market.CHILE, **kwargs):
        super().__init__(*args, **kwargs)
        self.market = market
        if market == Market.USDT:
            for name in ("bank_accounts", "price_clp"):
                del self.fields[name]
            self.fields["price_usdt"].required = True
            self.fields["price_usdt"].min_value = 0.01
            self.fields["wallets"].queryset = CryptoWallet.objects.all()
            self.fields["wallets"].label_from_instance = lambda w: str(w)
        else:
            for name in ("wallets", "price_usdt"):
                del self.fields[name]
            self.fields["price_clp"].required = True
            self.fields["bank_accounts"].queryset = BankAccount.objects.all()
            self.fields["bank_accounts"].label_from_instance = lambda a: f"{a} — {a.holder_name}"
        self.fields["slug"].required = False
        self.fields["draw_date"].widget = DT_WIDGET
        self.fields["draw_date"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]

    def clean_price_usdt(self):
        value = self.cleaned_data.get("price_usdt")
        if value is not None and value <= 0:
            raise forms.ValidationError("El precio debe ser mayor que 0.")
        return value

    def clean_price_clp(self):
        value = self.cleaned_data.get("price_clp")
        if value is not None and value < 1:
            raise forms.ValidationError("El precio debe ser mayor que 0.")
        return value

    def clean_slug(self):
        slug = self.cleaned_data.get("slug") or slugify(self.data.get("name", ""))[:170]
        if not slug:
            raise forms.ValidationError("No se pudo generar la dirección; escríbela.")
        base, n = slug, 2
        while Raffle.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    def clean_total_tickets(self):
        total = self.cleaned_data["total_tickets"]
        if total < 1:
            raise forms.ValidationError("Debe haber al menos 1 número.")
        if self.instance.pk:
            blocked = self.instance.tickets.filter(number__gt=total).exclude(status="available")
            if blocked.exists():
                nums = list(blocked.values_list("number", flat=True)[:8])
                raise forms.ValidationError(f"No puedes bajar a {total}: los números {nums} ya tienen compradores.")
        return total


class BankAccountForm(forms.ModelForm):
    class Meta:
        model = BankAccount
        fields = ["bank_name", "account_type", "account_number", "holder_name", "holder_rut",
                  "notification_email", "is_active", "sort_order"]


class WalletForm(forms.ModelForm):
    class Meta:
        model = CryptoWallet
        fields = ["label", "address", "is_active", "sort_order"]

    def clean_address(self):
        return self.cleaned_data["address"].strip()


class SiteConfigForm(forms.ModelForm):
    class Meta:
        model = SiteConfiguration
        fields = ["admin_notification_email", "contact_whatsapp", "promo_whatsapp", "ticket_reservation_minutes",
                  "proof_review_hours", "max_tickets_per_purchase"]


class PaymentEditForm(forms.ModelForm):
    """Corregir datos del comprador (p. ej. un correo mal escrito) y dejar notas internas."""

    class Meta:
        model = Payment
        fields = ["buyer_name", "buyer_phone", "buyer_email", "buyer_reference", "admin_notes"]
        widgets = {"admin_notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, market=Market.CHILE, **kwargs):
        super().__init__(*args, **kwargs)
        if market == Market.USDT:  # el TXID no se edita a mano: debe coincidir con el que validó el sistema
            del self.fields["buyer_reference"]


class ManualSaleForm(forms.Form):
    numbers = forms.CharField(label="Números", help_text="Ej. 5, 8, 20-25", max_length=500)
    buyer_name = forms.CharField(label="Nombre del comprador", max_length=150)
    buyer_phone = forms.CharField(label="Teléfono", max_length=30)
    buyer_email = forms.EmailField(label="Correo (opcional)", required=False)
    notes = forms.CharField(label="Notas (opcional)", required=False, widget=forms.Textarea(attrs={"rows": 2}))


class WinnerForm(forms.Form):
    number = forms.IntegerField(label="Número ganador (déjalo vacío para sortear al azar)", required=False, min_value=1)


class ModeratorCreateForm(forms.ModelForm):
    """Crea un moderador (staff sin permisos del Admin de Django) y elige a qué mercado(s) accede."""

    can_chile = forms.BooleanField(label="Puede moderar Chile", required=False)
    can_usdt = forms.BooleanField(label="Puede moderar USDT", required=False)
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput, min_length=8,
                               help_text="Mínimo 8 caracteres. Compártesela a la persona por un canal seguro.")

    class Meta:
        model = User
        fields = ["username", "first_name", "email"]

    def clean(self):
        data = super().clean()
        if not data.get("can_chile") and not data.get("can_usdt"):
            raise forms.ValidationError("Elige al menos un mercado.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = True
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class PasswordResetForm(forms.Form):
    password = forms.CharField(label="Nueva contraseña", widget=forms.PasswordInput, min_length=8)

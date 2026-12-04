from decimal import Decimal

from django import forms
from django.db.models import Sum
from django.utils import timezone

from .models import Payment


class PaymentCreateForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ("amount", "payment_method", "reference", "note")
        widgets = {
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "inputmode": "decimal"}),
            "payment_method": forms.TextInput(attrs={"placeholder": "Cash, card, bank transfer"}),
            "reference": forms.TextInput(attrs={"autocomplete": "off"}),
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, order, **kwargs):
        self.order = order
        super().__init__(*args, **kwargs)
        other_payments = order.payments.all()
        if self.instance.pk:
            other_payments = other_payments.exclude(pk=self.instance.pk)
        paid_elsewhere = other_payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        self.remaining_balance = max(order.total_price - paid_elsewhere, Decimal("0.00"))

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount > self.remaining_balance:
            raise forms.ValidationError(
                f"Payment cannot exceed the remaining balance of ₱{self.remaining_balance:.2f}."
            )
        return amount

    def save_for_user(self, user):
        payment = super().save(commit=False)
        payment.order = self.order
        if payment.pk:
            payment.updated_by = user
            payment.updated_at = timezone.now()
        else:
            payment.recorded_by = user
        payment.save()
        return payment

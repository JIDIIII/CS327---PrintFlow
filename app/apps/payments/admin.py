from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "amount", "paid_at", "payment_method", "recorded_by", "updated_by")
    list_filter = ("payment_method", "paid_at")
    search_fields = ("order__order_number", "order__customer__name", "reference")
    readonly_fields = ("recorded_by", "updated_by", "created_at", "updated_at")

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        with transaction.atomic():
            if change:
                obj.updated_by = request.user
                obj.updated_at = timezone.now()
            else:
                obj.recorded_by = request.user
            super().save_model(request, obj, form, change)

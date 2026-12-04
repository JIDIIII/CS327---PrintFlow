from django.contrib import admin
from django.db import transaction

from .models import Order, OrderItem, OrderStatusHistory, PrintService, ProductionStatus


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer", "service", "deadline", "status", "total_price")
    list_filter = ("status", "service", "deadline")
    search_fields = ("order_number", "customer__name", "service__name")
    readonly_fields = ("created_at", "updated_at", "completed_at")

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        previous_status = None
        if change:
            previous_status = Order.objects.filter(pk=obj.pk).values_list("status", flat=True).first()

        with transaction.atomic():
            super().save_model(request, obj, form, change)
            if not change or previous_status != obj.status:
                OrderStatusHistory.objects.create(
                    order=obj,
                    from_status=previous_status or "",
                    to_status=obj.status,
                    changed_by=request.user,
                    note="Updated in Django admin.",
                )


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("order", "from_status", "to_status", "changed_by", "changed_at")
    list_filter = ("to_status", "changed_at")
    search_fields = ("order__order_number", "changed_by__username", "note")
    readonly_fields = tuple(field.name for field in OrderStatusHistory._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register([PrintService, OrderItem, ProductionStatus])

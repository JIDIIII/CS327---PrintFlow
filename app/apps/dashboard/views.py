from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone

from apps.customers.models import Customer
from apps.orders.models import Order, OrderStatus


@login_required
def dashboard_view(request):
    now = timezone.now()
    due_soon_days = settings.PRINTFLOW_DUE_SOON_DAYS
    active_statuses = (OrderStatus.PENDING, OrderStatus.IN_PROGRESS, OrderStatus.READY_FOR_PICKUP)
    excluded_statuses = (OrderStatus.COMPLETED, OrderStatus.CANCELLED)
    summary = Order.objects.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status=OrderStatus.PENDING)),
        in_progress=Count("pk", filter=Q(status=OrderStatus.IN_PROGRESS)),
        ready=Count("pk", filter=Q(status=OrderStatus.READY_FOR_PICKUP)),
        completed=Count("pk", filter=Q(status=OrderStatus.COMPLETED)),
        ongoing=Count(
            "pk",
            filter=Q(status__in=(OrderStatus.IN_PROGRESS, OrderStatus.READY_FOR_PICKUP)),
        ),
        overdue=Count(
            "pk",
            filter=Q(deadline__lt=now) & ~Q(status__in=excluded_statuses),
        ),
    )
    recent_orders = Order.objects.select_related("customer", "service").order_by("-created_at")[:6]
    upcoming_deadlines = (
        Order.objects.select_related("customer", "service")
        .filter(deadline__gte=now, deadline__lte=now + timedelta(days=due_soon_days))
        .filter(status__in=active_statuses)
        .order_by("deadline")[:5]
    )
    overdue_orders = (
        Order.objects.select_related("customer", "service")
        .filter(deadline__lt=now, status__in=active_statuses)
        .order_by("deadline")[:5]
    )
    return render(
        request,
        "dashboard/dashboard.html",
        {
            "summary": summary,
            "customer_count": Customer.objects.count(),
            "recent_orders": recent_orders,
            "upcoming_deadlines": upcoming_deadlines,
            "overdue_orders": overdue_orders,
            "due_soon_days": due_soon_days,
        },
    )

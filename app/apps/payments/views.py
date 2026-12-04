from datetime import date
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.urls import reverse

from apps.orders.models import Order, PaymentStatus
from .forms import PaymentCreateForm

from .models import Payment


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


@login_required
def payment_list(request):
    order_paid_total = (
        Payment.objects.filter(order_id=OuterRef("order_id"))
        .order_by()
        .values("order_id")
        .annotate(total=Sum("amount"))
        .values("total")[:1]
    )
    payments = Payment.objects.select_related(
        "order", "order__customer", "recorded_by"
    ).annotate(
        order_paid_total=Coalesce(
            Subquery(
                order_paid_total,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            Value(Decimal("0.00")),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
    )

    search = request.GET.get("q", "").strip()[:100]
    selected_status = request.GET.get("status", "").strip()[:50]
    date_from = request.GET.get("date_from", "").strip()[:10]
    date_to = request.GET.get("date_to", "").strip()[:10]
    parsed_from = _parse_date(date_from)
    parsed_to = _parse_date(date_to)
    date_error = bool((date_from and not parsed_from) or (date_to and not parsed_to))
    if parsed_from and parsed_to and parsed_from > parsed_to:
        date_error = True
        parsed_from = parsed_to = None

    status_choices = [
        choice for choice in PaymentStatus.choices if choice[0] != PaymentStatus.UNPAID
    ]
    status_values = {value for value, _label in status_choices}
    if selected_status not in status_values:
        selected_status = ""

    if search:
        payments = payments.filter(
            Q(order__order_number__icontains=search)
            | Q(order__customer__name__icontains=search)
            | Q(payment_method__icontains=search)
            | Q(reference__icontains=search)
        )
    if selected_status == PaymentStatus.PARTIALLY_PAID:
        payments = payments.filter(
            order_paid_total__gt=Decimal("0.00"),
            order_paid_total__lt=F("order__total_price"),
        )
    elif selected_status == PaymentStatus.PAID:
        payments = payments.filter(order_paid_total__gte=F("order__total_price"))
    if parsed_from:
        payments = payments.filter(paid_at__date__gte=parsed_from)
    if parsed_to:
        payments = payments.filter(paid_at__date__lte=parsed_to)

    summary = payments.aggregate(
        count=Count("pk"),
        amount=Sum("amount"),
        orders=Count("order_id", distinct=True),
    )
    page = Paginator(payments, 10).get_page(request.GET.get("page"))
    for payment in page.object_list:
        if payment.order_paid_total < payment.order.total_price:
            payment.order_payment_label = PaymentStatus.PARTIALLY_PAID.label
            payment.order_payment_key = "partial"
        else:
            payment.order_payment_label = PaymentStatus.PAID.label
            payment.order_payment_key = "paid"

    return render(
        request,
        "payments/payment_list.html",
        {
            "payments": page,
            "summary": summary,
            "search": search,
            "status_choices": status_choices,
            "selected_status": selected_status,
            "date_from": date_from,
            "date_to": date_to,
            "date_error": date_error,
        },
    )


@login_required
def payment_create(request, order_id):
    order = get_object_or_404(Order.objects.select_related("customer"), pk=order_id)
    form = PaymentCreateForm(request.POST or None, order=order)
    if request.method == "POST" and form.is_valid():
        payment = form.save_for_user(request.user)
        messages.success(request, f"Payment #{payment.pk} was recorded.")
        return redirect(reverse("orders:detail", args=[order.pk]))

    return render(
        request,
        "payments/payment_form.html",
        {"form": form, "order": order, "remaining": form.remaining_balance},
    )


@login_required
def payment_edit(request, payment_id):
    payment = get_object_or_404(
        Payment.objects.select_related("order", "order__customer", "recorded_by"),
        pk=payment_id,
    )
    order = payment.order
    form = PaymentCreateForm(request.POST or None, order=order, instance=payment)
    if request.method == "POST" and form.is_valid():
        payment = form.save_for_user(request.user)
        messages.success(request, f"Payment #{payment.pk} was updated.")
        return redirect(reverse("orders:detail", args=[order.pk]))

    return render(
        request,
        "payments/payment_form.html",
        {
            "form": form,
            "order": order,
            "payment": payment,
            "remaining": form.remaining_balance,
        },
    )

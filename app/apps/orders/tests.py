from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.admin.sites import AdminSite
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.customers.models import Customer
from apps.payments.models import Payment

from .admin import OrderAdmin
from .models import Order, OrderItem, OrderStatus, OrderStatusHistory, PrintService


class OrdersPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="shopoperator",
            password="PrintFlow!2026Demo",
        )
        self.customer = Customer.objects.create(
            name="Morgan Lee",
            email="morgan@example.com",
        )
        self.service = PrintService.objects.create(
            name="Poster printing",
            price=Decimal("12.50"),
            is_active=True,
        )
        self.order = Order.objects.create(
            order_number="PF-ORDER0001",
            customer=self.customer,
            service=self.service,
            size="A3",
            quantity=2,
            total_price=Decimal("25.00"),
            deadline=timezone.now() + timedelta(days=2),
            created_by=self.user,
        )
        self.client.force_login(self.user)

    def test_orders_page_uses_actual_values_and_related_payment_data(self):
        Payment.objects.create(
            order=self.order,
            amount=Decimal("10.00"),
            recorded_by=self.user,
        )

        response = self.client.get(reverse("orders:list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "PF-ORDER0001")
        self.assertContains(response, "Morgan Lee")
        self.assertContains(response, "Partially Paid")
        self.assertEqual(response.context["summary"]["total"], 1)
        self.assertEqual(response.context["summary"]["pending"], 1)

    def test_search_and_status_filters_work(self):
        response = self.client.get(
            reverse("orders:list"),
            {"q": "Morgan", "status": OrderStatus.PENDING},
        )
        self.assertContains(response, "PF-ORDER0001")

        response = self.client.get(
            reverse("orders:list"),
            {"q": "Morgan", "status": OrderStatus.COMPLETED},
        )
        self.assertContains(response, "No matching orders")

    def test_service_and_deadline_filters_combine_with_search_and_status(self):
        other_service = PrintService.objects.create(name="Large format", price=Decimal("20.00"))
        other_order = Order.objects.create(
            order_number="PF-ORDER0002",
            customer=self.customer,
            service=other_service,
            size="A2",
            quantity=1,
            total_price=Decimal("20.00"),
            deadline=timezone.now() + timedelta(days=12),
            created_by=self.user,
        )
        deadline_day = (timezone.localdate() + timedelta(days=1)).isoformat()
        through_day = (timezone.localdate() + timedelta(days=4)).isoformat()

        response = self.client.get(
            reverse("orders:list"),
            {
                "q": "Morgan",
                "status": OrderStatus.PENDING,
                "service": str(self.service.pk),
                "date_from": deadline_day,
                "date_to": through_day,
            },
        )

        results = list(response.context["orders"].object_list)
        self.assertEqual([order.pk for order in results], [self.order.pk])
        self.assertNotIn(other_order.pk, [order.pk for order in results])

    def test_order_history_keeps_only_completed_and_cancelled_orders(self):
        completed = Order.objects.create(
            order_number="PF-HISTORY001",
            customer=self.customer,
            service=self.service,
            size="A4",
            quantity=1,
            total_price=Decimal("12.50"),
            deadline=timezone.now() + timedelta(days=1),
            status=OrderStatus.COMPLETED,
            created_by=self.user,
        )
        cancelled = Order.objects.create(
            order_number="PF-HISTORY002",
            customer=self.customer,
            service=self.service,
            size="A4",
            quantity=1,
            total_price=Decimal("12.50"),
            deadline=timezone.now() + timedelta(days=1),
            status=OrderStatus.CANCELLED,
            created_by=self.user,
        )

        response = self.client.get(reverse("orders:history"), {"q": "Morgan"})

        visible_ids = {order.pk for order in response.context["orders"].object_list}
        self.assertEqual(visible_ids, {completed.pk, cancelled.pk})
        self.assertContains(response, "Order history")
        self.assertNotContains(response, self.order.order_number)

    def test_admin_status_changes_create_an_audit_event(self):
        self.order.status = OrderStatus.COMPLETED
        request = type("Request", (), {"user": self.user})()
        order_admin = OrderAdmin(Order, AdminSite())

        order_admin.save_model(request, self.order, form=None, change=True)

        event = self.order.status_history.get()
        self.assertEqual(event.from_status, OrderStatus.PENDING)
        self.assertEqual(event.to_status, OrderStatus.COMPLETED)
        self.assertEqual(event.changed_by, self.user)

    def test_empty_orders_state_and_zero_summary(self):
        Order.objects.all().delete()
        response = self.client.get(reverse("orders:list"))
        self.assertContains(response, "No orders yet")
        self.assertEqual(response.context["summary"]["total"], 0)

    def test_order_list_payment_summary_does_not_query_per_row(self):
        for index in range(5):
            Order.objects.create(
                order_number=f"PF-BATCH{index:04d}",
                customer=self.customer,
                service=self.service,
                size="A4",
                quantity=1,
                total_price=Decimal("12.50"),
                deadline=timezone.now() + timedelta(days=3),
                created_by=self.user,
            )

        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(reverse("orders:list"))

        self.assertEqual(response.status_code, 200)
        payment_queries = [
            query for query in captured.captured_queries
            if "payments_payment" in query["sql"]
        ]
        self.assertLessEqual(len(payment_queries), 2)

    def test_new_order_is_created_with_existing_models_and_price(self):
        deadline = (timezone.now() + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(
            reverse("orders:create"),
            {
                "customer": self.customer.pk,
                "service": self.service.pk,
                "size": "A4",
                "quantity": 3,
                "deadline": deadline,
                "special_instructions": "Matte finish",
            },
        )

        order = Order.objects.exclude(pk=self.order.pk).get()
        self.assertRedirects(response, reverse("orders:detail", args=[order.pk]))
        self.assertEqual(order.total_price, Decimal("37.50"))
        self.assertEqual(order.created_by, self.user)
        self.assertEqual(OrderItem.objects.filter(order=order).count(), 1)
        self.assertEqual(
            OrderStatusHistory.objects.filter(order=order, to_status=OrderStatus.PENDING).count(),
            1,
        )

    def test_zero_quantity_is_rejected_when_creating_an_order(self):
        deadline = (timezone.now() + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(
            reverse("orders:create"),
            {
                "customer": self.customer.pk,
                "service": self.service.pk,
                "size": "A4",
                "quantity": "0",
                "deadline": deadline,
                "special_instructions": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("quantity", response.context["form"].errors)
        self.assertEqual(Order.objects.count(), 1)

    def test_order_can_be_edited_without_changing_its_number_or_status_history(self):
        deadline = (timezone.now() + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(
            reverse("orders:edit", args=[self.order.pk]),
            {
                "customer": self.customer.pk,
                "service": self.service.pk,
                "size": "A2",
                "quantity": 4,
                "deadline": deadline,
                "special_instructions": "Gloss finish",
            },
        )
        self.assertRedirects(response, reverse("orders:detail", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.order_number, "PF-ORDER0001")
        self.assertEqual(self.order.total_price, Decimal("50.00"))
        self.assertEqual(self.order.size, "A2")
        self.assertEqual(self.order.items.get().quantity, 4)
        self.assertEqual(self.order.status_history.count(), 0)

    def test_status_change_is_saved_with_history_and_note(self):
        response = self.client.post(
            reverse("orders:detail", args=[self.order.pk]),
            {"status": OrderStatus.IN_PROGRESS, "note": "Production started"},
        )
        self.assertRedirects(response, reverse("orders:detail", args=[self.order.pk]))
        self.order.refresh_from_db()
        event = self.order.status_history.first()
        self.assertEqual(self.order.status, OrderStatus.IN_PROGRESS)
        self.assertEqual(event.from_status, OrderStatus.PENDING)
        self.assertEqual(event.to_status, OrderStatus.IN_PROGRESS)
        self.assertEqual(event.changed_by, self.user)
        self.assertEqual(event.note, "Production started")

    def test_order_can_move_through_every_required_status_with_history(self):
        statuses = [
            OrderStatus.IN_PROGRESS,
            OrderStatus.READY_FOR_PICKUP,
            OrderStatus.COMPLETED,
            OrderStatus.CANCELLED,
        ]
        for status in statuses:
            response = self.client.post(
                reverse("orders:detail", args=[self.order.pk]),
                {"status": status, "note": f"Moved to {status.label}"},
            )
            self.assertRedirects(response, reverse("orders:detail", args=[self.order.pk]))
            self.order.refresh_from_db()
            self.assertEqual(self.order.status, status)
            if status == OrderStatus.COMPLETED:
                self.assertIsNotNone(self.order.completed_at)

        events = list(self.order.status_history.order_by("id"))
        self.assertEqual([event.to_status for event in events], statuses)
        self.assertTrue(all(event.changed_by == self.user for event in events))
        self.assertIsNone(self.order.completed_at)

    def test_orders_require_login_and_detail_does_not_expose_an_unknown_id(self):
        self.client.logout()
        response = self.client.get(reverse("orders:list"))
        self.assertRedirects(response, f"{reverse('login:login')}?next={reverse('orders:list')}")

        self.client.force_login(self.user)
        missing = self.client.get(reverse("orders:detail", args=[99999]))
        self.assertEqual(missing.status_code, 404)

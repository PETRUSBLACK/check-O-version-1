"""
The money rules. These are the tests that matter most in the whole project:
a mistake here is somebody's real naira.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.businesses.choices import BusinessStatus
from apps.businesses.models import Business
from apps.cart.services.cart_service import add_to_cart, checkout_cart
from apps.finance import services as finance
from apps.finance.models import (
    EarningState,
    FinanceSettings,
    LedgerAdjustment,
    OrderEarning,
    Settlement,
    SettlementStatus,
)
from apps.notifications.models import Notification
from apps.orders.models import Order, OrderStatus
from apps.orders.services.order_service import cancel_order, transition_order_status
from apps.products.models import Product
from apps.users.models import User, UserRole

LONG_AGO = timezone.now() - timedelta(days=400)


def make_shop(slug, *, approved_long_ago=True):
    owner = User.objects.create_user(email=f"{slug}@example.com", password="testpass12345", role=UserRole.VENDOR)
    shop = Business.objects.create(
        owner=owner, name=slug.title(), slug=slug, legal_name=slug.title() + " Ltd",
        registration_number="RC" + slug[:6].upper(), status=BusinessStatus.APPROVED,
        verified_at=LONG_AGO if approved_long_ago else timezone.now(),
    )
    return owner, shop


class Base(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="boss@example.com", password="testpass12345", role=UserRole.ADMIN, is_staff=True,
        )
        self.owner, self.shop = make_shop("alpha")
        self.customer = User.objects.create_user(email="buyer@example.com", password="testpass12345")
        self.n = 0

    def paid_order(self, shop=None, price="10000.00", qty=1, to=OrderStatus.PAID):
        shop = shop or self.shop
        self.n += 1
        product = Product.objects.create(
            business=shop, name=f"Item {self.n}", price=Decimal(price), stock=50, is_active=True,
        )
        add_to_cart(customer=self.customer, product_id=product.id, quantity=qty)
        group = checkout_cart(customer=self.customer)
        order = group.orders.get(business=shop)
        # Walk it through the real transitions so the money hooks fire as they will in production.
        order.status = OrderStatus.PENDING_PAYMENT
        order.save(update_fields=["status"])
        transition_order_status(order_id=order.pk, to_status=OrderStatus.PAID.value)
        order.refresh_from_db()
        return order

    def collect(self, order):
        for step in (OrderStatus.PROCESSING, OrderStatus.READY_FOR_PICKUP, OrderStatus.COLLECTED):
            transition_order_status(order_id=order.pk, to_status=step.value)
        order.refresh_from_db()
        return order


class CommissionTest(Base):
    def test_five_percent_by_default(self):
        percent, amount = finance.commission_for(self.shop, Decimal("10000"))
        self.assertEqual((percent, amount), (Decimal("5.00"), Decimal("500.00")))

    def test_minimum_commission_applies_to_small_orders(self):
        _, amount = finance.commission_for(self.shop, Decimal("500"))  # 5% is 25, floor is 100
        self.assertEqual(amount, Decimal("100.00"))

    def test_commission_never_exceeds_the_goods(self):
        _, amount = finance.commission_for(self.shop, Decimal("60"))
        self.assertEqual(amount, Decimal("60.00"))

    def test_a_new_shop_pays_nothing_in_its_free_month(self):
        _, shop = make_shop("fresh", approved_long_ago=False)
        self.assertEqual(finance.commission_for(shop, Decimal("10000")), (Decimal("0.00"), Decimal("0.00")))

    def test_commission_starts_once_the_free_month_is_over(self):
        _, shop = make_shop("aging")
        shop.verified_at = timezone.now() - timedelta(days=31)
        shop.save()
        self.assertEqual(finance.commission_for(shop, Decimal("10000"))[1], Decimal("500.00"))

    def test_a_shop_can_have_its_own_rate_including_zero(self):
        profile = finance.vendor_finance(self.shop)
        profile.commission_percent = Decimal("0")
        profile.save()
        self.assertEqual(finance.commission_for(self.shop, Decimal("10000"))[1], Decimal("0.00"))
        profile.commission_percent = Decimal("8")
        profile.save()
        self.assertEqual(finance.commission_for(self.shop, Decimal("10000"))[1], Decimal("800.00"))

    def test_the_default_can_be_changed_in_settings(self):
        conf = FinanceSettings.load()
        conf.commission_percent = Decimal("3")
        conf.save()
        self.assertEqual(finance.commission_for(self.shop, Decimal("10000"))[1], Decimal("300.00"))


class LedgerFlowTest(Base):
    def test_a_paid_order_starts_waiting_with_the_right_split(self):
        order = self.paid_order(price="10000.00")
        e = order.earning
        self.assertEqual(e.state, EarningState.WAITING)
        self.assertEqual(e.goods_total, Decimal("10000.00"))
        self.assertEqual(e.commission_amount, Decimal("500.00"))
        self.assertEqual(e.vendor_amount, Decimal("9500.00"))

    def test_delivery_fee_goes_to_the_shop_and_is_not_charged_commission(self):
        order = self.paid_order(price="10000.00")
        Order.objects.filter(pk=order.pk).update(delivery_fee=Decimal("1500.00"), total=Decimal("11500.00"))
        OrderEarning.objects.filter(order=order).delete()
        order.refresh_from_db()
        finance.record_paid(order)
        e = OrderEarning.objects.get(order=order)
        self.assertEqual(e.commission_amount, Decimal("500.00"))
        self.assertEqual(e.vendor_amount, Decimal("11000.00"))  # 10000 goods - 500 commission + 1500 delivery

    def test_the_owner_is_told_when_someone_pays(self):
        self.paid_order()
        self.assertTrue(Notification.objects.filter(user=self.admin, event_type="finance.payment_received").exists())

    def test_collecting_makes_it_payable_and_tells_the_owner(self):
        order = self.collect(self.paid_order())
        self.assertEqual(order.earning.state, EarningState.PAYABLE)
        self.assertTrue(Notification.objects.filter(user=self.admin, event_type="finance.order_completed").exists())

    def test_a_cancelled_paid_order_owes_the_shop_nothing(self):
        order = self.paid_order()
        cancel_order(order_id=order.pk, user=self.customer, reason="customer_request")
        order.refresh_from_db()
        self.assertEqual(order.earning.state, EarningState.VOID)

    def test_a_ledger_failure_never_blocks_the_order(self):
        from unittest import mock

        order = self.paid_order()
        with mock.patch("apps.finance.services.mark_payable", side_effect=RuntimeError("boom")):
            order = self.collect(order)
        self.assertEqual(order.status, OrderStatus.COLLECTED)  # the shopper still gets their goods


class SettlementTest(Base):
    def test_only_payable_orders_are_settled(self):
        waiting = self.paid_order()
        done = self.collect(self.paid_order())
        result = finance.run_nightly_settlement()
        self.assertEqual(result["batches"], 1)
        settlement = Settlement.objects.get()
        self.assertEqual(settlement.net_amount, Decimal("9500.00"))
        self.assertEqual(settlement.order_count, 1)
        waiting.earning.refresh_from_db()
        done.earning.refresh_from_db()
        self.assertEqual(waiting.earning.state, EarningState.WAITING)
        self.assertEqual(done.earning.state, EarningState.SETTLED)

    def test_bank_details_added_after_the_batch_reach_an_unpaid_batch(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        batch = Settlement.objects.get()
        self.assertEqual(batch.account_number, "")
        api = APIClient()
        api.force_authenticate(self.owner)
        res = api.put("/api/vendor/bank-details/", {
            "bank_name": "GTBank", "account_number": "0123456789", "account_name": "Shop Alpha",
        }, format="json")
        self.assertEqual(res.status_code, 200)
        batch.refresh_from_db()
        self.assertEqual(batch.account_number, "0123456789")
        self.assertEqual(batch.bank_name, "GTBank")

    def test_a_paid_batch_keeps_the_bank_it_was_paid_to(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        batch = Settlement.objects.get()
        finance.mark_settlement_paid(batch)
        api = APIClient()
        api.force_authenticate(self.owner)
        api.put("/api/vendor/bank-details/", {
            "bank_name": "GTBank", "account_number": "0123456789", "account_name": "Shop Alpha",
        }, format="json")
        batch.refresh_from_db()
        self.assertEqual(batch.account_number, "")

    def test_running_it_twice_never_pays_anything_twice(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        finance.run_nightly_settlement()
        self.assertEqual(Settlement.objects.count(), 1)
        self.assertEqual(Settlement.objects.get().net_amount, Decimal("9500.00"))

    def test_an_order_collected_after_the_run_waits_for_the_next_night(self):
        first = self.collect(self.paid_order())
        today = timezone.now()
        finance.run_nightly_settlement(now=today)
        late = self.collect(self.paid_order())
        finance.run_nightly_settlement(now=today)  # same night again: this shop already ran
        self.assertEqual(Settlement.objects.count(), 1)
        finance.run_nightly_settlement(now=today + timedelta(days=1))
        self.assertEqual(Settlement.objects.count(), 2)
        late.earning.refresh_from_db()
        self.assertEqual(late.earning.state, EarningState.SETTLED)

    def test_each_shop_gets_its_own_batch(self):
        _, beta = make_shop("beta")
        self.collect(self.paid_order())
        self.collect(self.paid_order(shop=beta, price="20000.00"))
        finance.run_nightly_settlement()
        amounts = {s.business.slug: s.net_amount for s in Settlement.objects.all()}
        self.assertEqual(amounts, {"alpha": Decimal("9500.00"), "beta": Decimal("19000.00")})

    def test_a_refund_after_payout_comes_off_the_next_payout(self):
        refunded = self.collect(self.paid_order())
        today = timezone.now()
        finance.run_nightly_settlement(now=today)
        # The shopper is refunded after the shop was already put in a batch.
        finance.void_earning(refunded)
        self.assertEqual(LedgerAdjustment.objects.get().amount, Decimal("-9500.00"))
        self.collect(self.paid_order(price="20000.00"))
        finance.run_nightly_settlement(now=today + timedelta(days=1))
        second = Settlement.objects.order_by("-settlement_date").first()
        self.assertEqual(second.gross_amount, Decimal("19000.00"))
        self.assertEqual(second.adjustments_total, Decimal("-9500.00"))
        self.assertEqual(second.net_amount, Decimal("9500.00"))

    def test_a_deduction_bigger_than_the_payout_carries_forward(self):
        refunded = self.collect(self.paid_order(price="20000.00"))  # shop was owed 19000
        today = timezone.now()
        finance.run_nightly_settlement(now=today)
        finance.void_earning(refunded)
        self.collect(self.paid_order(price="10000.00"))  # next payout only 9500
        finance.run_nightly_settlement(now=today + timedelta(days=1))
        second = Settlement.objects.order_by("-settlement_date").first()
        self.assertEqual(second.net_amount, Decimal("0.00"))
        self.assertEqual(second.adjustments_total, Decimal("-9500.00"))
        carried = LedgerAdjustment.objects.get(settlement__isnull=True)
        self.assertEqual(carried.amount, Decimal("-9500.00"))  # 19000 - 9500 still owed back

    def test_the_monthly_fee_is_taken_once_a_month(self):
        profile = finance.vendor_finance(self.shop)
        profile.monthly_fee = Decimal("2000.00")
        profile.save()
        self.collect(self.paid_order())
        today = timezone.now()
        finance.run_nightly_settlement(now=today)
        self.assertEqual(Settlement.objects.get().net_amount, Decimal("7500.00"))  # 9500 - 2000
        self.collect(self.paid_order())
        finance.run_nightly_settlement(now=today + timedelta(hours=26))
        month = today.astimezone(finance.LAGOS).strftime("%Y-%m")
        next_month = (today + timedelta(hours=26)).astimezone(finance.LAGOS).strftime("%Y-%m")
        fees = LedgerAdjustment.objects.filter(reason="monthly_fee").count()
        self.assertEqual(fees, 1 if month == next_month else 2)

    def test_orders_paid_before_this_feature_are_picked_up(self):
        order = self.paid_order()
        Order.objects.filter(pk=order.pk).update(status=OrderStatus.COLLECTED)
        OrderEarning.objects.filter(order=order).delete()
        finance.run_nightly_settlement()
        self.assertEqual(Settlement.objects.get().net_amount, Decimal("9500.00"))

    def test_marking_paid_tells_the_shop_once(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        s = Settlement.objects.get()
        finance.mark_settlement_paid(s, "TRF-123")
        finance.mark_settlement_paid(s, "TRF-123")
        s.refresh_from_db()
        self.assertEqual(s.status, SettlementStatus.PAID)
        self.assertEqual(Notification.objects.filter(user=self.owner, event_type="finance.payout_paid").count(), 1)

    def test_the_bank_details_are_copied_onto_the_batch(self):
        profile = finance.vendor_finance(self.shop)
        profile.bank_name, profile.account_number, profile.account_name = "GTBank", "0123456789", "Alpha Ltd"
        profile.save()
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        s = Settlement.objects.get()
        self.assertEqual((s.bank_name, s.account_number), ("GTBank", "0123456789"))

    def test_the_scheduler_runs_settlement_at_midnight_lagos(self):
        from unittest import mock

        from core.task_runner import run_due_tasks

        self.collect(self.paid_order())
        midnight = datetime(2026, 12, 1, 0, 1, tzinfo=finance.LAGOS)
        with mock.patch("tasks.run_all_frequent_tasks"), mock.patch("tasks.run_all_hourly_tasks"), \
                mock.patch("tasks.renew_subscriptions"), mock.patch("tasks.expire_unconfirmed_subscriptions"):
            out = run_due_tasks(now=midnight)
        self.assertIn("daily", out["ran"])
        self.assertEqual(Settlement.objects.count(), 1)


class VendorApiTest(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def test_a_vendor_sees_waiting_and_ready_totals(self):
        self.collect(self.paid_order())            # 9500 ready
        self.paid_order(price="20000.00")          # 19000 waiting
        self.api.force_authenticate(self.owner)
        res = self.api.get("/api/vendor/earnings/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["ready_to_be_paid"], "9500.00")
        self.assertEqual(res.data["waiting_for_collection"], "19000.00")
        self.assertEqual(len(res.data["items"]), 2)

    def test_cancelled_orders_are_not_listed(self):
        order = self.paid_order()
        cancel_order(order_id=order.pk, user=self.customer, reason="customer_request")
        self.api.force_authenticate(self.owner)
        res = self.api.get("/api/vendor/earnings/")
        self.assertEqual(res.data["items"], [])

    def test_a_vendor_never_sees_another_shops_money(self):
        other_owner, other = make_shop("other")
        self.collect(self.paid_order(shop=other, price="50000.00"))
        self.api.force_authenticate(self.owner)
        res = self.api.get("/api/vendor/earnings/")
        self.assertEqual(res.data["items"], [])
        self.assertEqual(res.data["ready_to_be_paid"], "0.00")

    def test_a_customer_cannot_open_it(self):
        self.api.force_authenticate(self.customer)
        self.assertEqual(self.api.get("/api/vendor/earnings/").status_code, 403)

    def test_bank_details_can_be_saved_and_read_back(self):
        self.api.force_authenticate(self.owner)
        res = self.api.put("/api/vendor/bank-details/", {
            "bank_name": "GTBank", "account_number": "0123456789", "account_name": "Alpha Ltd",
        }, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["complete"])
        self.assertEqual(self.api.get("/api/vendor/bank-details/").data["account_number"], "0123456789")

    def test_a_bad_account_number_is_refused(self):
        self.api.force_authenticate(self.owner)
        res = self.api.put("/api/vendor/bank-details/", {
            "bank_name": "GTBank", "account_number": "12345", "account_name": "Alpha Ltd",
        }, format="json")
        self.assertEqual(res.status_code, 400)


class AdminPagesTest(Base):
    def setUp(self):
        super().setUp()
        self.admin.is_superuser = True
        self.admin.save()
        self.client.force_login(self.admin)

    def test_the_money_pages_open(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        for url in (
            "/admin/finance/vendoroverview/",
            "/admin/finance/settlement/",
            "/admin/finance/orderearning/",
            "/admin/finance/vendorfinance/",
            "/admin/finance/financesettings/",
            "/admin/finance/ledgeradjustment/",
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_a_vendor_page_shows_its_orders(self):
        self.collect(self.paid_order())
        res = self.client.get(f"/admin/finance/vendoroverview/{self.shop.pk}/change/")
        self.assertEqual(res.status_code, 200)

    def test_marking_a_batch_paid_from_the_admin(self):
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        s = Settlement.objects.get()
        res = self.client.post("/admin/finance/settlement/", {
            "action": "mark_paid", "_selected_action": [str(s.pk)],
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        s.refresh_from_db()
        self.assertEqual(s.status, SettlementStatus.PAID)

    def test_the_bank_export_lists_who_to_pay(self):
        profile = finance.vendor_finance(self.shop)
        profile.bank_name, profile.account_number, profile.account_name = "GTBank", "0123456789", "Alpha Ltd"
        profile.save()
        self.collect(self.paid_order())
        finance.run_nightly_settlement()
        s = Settlement.objects.get()
        res = self.client.post("/admin/finance/settlement/", {
            "action": "export_for_bank", "_selected_action": [str(s.pk)],
        })
        body = res.content.decode()
        self.assertIn("0123456789", body)
        self.assertIn("9500.00", body)

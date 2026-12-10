"""The shop side of the tool: selling real products at the till, stock, and low-stock alerts."""
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.businesses.choices import BusinessCategory, BusinessStatus
from apps.businesses.models import Business
from apps.notifications.models import Notification
from apps.products.models import InventoryMovement, Product
from apps.salon import services as salon
from apps.salon.models import Job, JobLine, Staff
from apps.users.models import User, UserRole


def make_shop(slug, category=BusinessCategory.RETAIL):
    owner = User.objects.create_user(email=f"{slug}@example.com", password="testpass12345", role=UserRole.VENDOR)
    shop = Business.objects.create(
        owner=owner, name=slug.title(), slug=slug, legal_name=slug.title() + " Ltd",
        registration_number="RC" + slug[:6].upper(), status=BusinessStatus.APPROVED, category=category,
    )
    return owner, shop


def make_product(shop, name, price, stock, cost="0", threshold=5, **kw):
    return Product.objects.create(
        business=shop, name=name, slug=f"{shop.slug}-{name.lower().replace(' ', '-')}", price=Decimal(price),
        cost_price=Decimal(cost), stock=stock, low_stock_threshold=threshold, **kw,
    )


class Base(TestCase):
    def setUp(self):
        self.owner, self.shop = make_shop("mama")
        self.noodles = make_product(self.shop, "Noodles carton", "6500", 10, cost="5000", threshold=3)
        self.oil = make_product(self.shop, "Groundnut oil", "4000", 20, cost="3200", threshold=5)
        self.ada = Staff.objects.create(salon=self.shop, name="Ada")

    def sell(self, lines, payments=None, **kw):
        total = sum(Decimal(l.get("unit_price", l["catalog_product"].price)) * l.get("quantity", 1) for l in lines)
        payments = payments or [{"method": "cash", "amount": total}]
        return salon.record_job(salon=self.shop, user=self.owner, lines=lines, payments=payments, **kw)


class TillStockTest(Base):
    def test_a_sale_takes_the_items_off_the_shelf(self):
        self.sell([{"catalog_product": self.noodles, "quantity": 2}, {"catalog_product": self.oil, "quantity": 1}])
        self.noodles.refresh_from_db()
        self.oil.refresh_from_db()
        self.assertEqual(self.noodles.stock, 8)
        self.assertEqual(self.oil.stock, 19)

    def test_the_sale_total_uses_the_catalogue_price(self):
        job = self.sell([{"catalog_product": self.noodles, "quantity": 2}])
        self.assertEqual(job.total, Decimal("13000.00"))
        line = job.lines.get()
        self.assertEqual(line.description, "Noodles carton")
        self.assertEqual(line.catalog_product_id, self.noodles.pk)

    def test_the_cost_is_copied_onto_the_line_so_profit_stays_right(self):
        job = self.sell([{"catalog_product": self.noodles, "quantity": 2}])
        self.assertEqual(job.lines.get().cost_amount, Decimal("10000.00"))
        self.noodles.cost_price = Decimal("9999")
        self.noodles.save()
        self.assertEqual(JobLine.objects.get(job=job).cost_amount, Decimal("10000.00"))

    def test_selling_more_than_is_in_stock_is_refused_and_nothing_changes(self):
        with self.assertRaises(salon.SalonError) as ctx:
            self.sell([{"catalog_product": self.oil, "quantity": 1}, {"catalog_product": self.noodles, "quantity": 11}])
        self.assertIn("only 10 left", str(ctx.exception))
        self.noodles.refresh_from_db()
        self.oil.refresh_from_db()
        self.assertEqual((self.noodles.stock, self.oil.stock), (10, 20))
        self.assertEqual(Job.objects.count(), 0)

    def test_payments_that_do_not_add_up_leave_the_stock_untouched(self):
        with self.assertRaises(salon.SalonError):
            self.sell([{"catalog_product": self.noodles, "quantity": 2}], payments=[{"method": "cash", "amount": "100"}])
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 10)

    def test_the_same_product_twice_in_one_sale_is_counted_twice(self):
        self.sell([{"catalog_product": self.noodles, "quantity": 4}, {"catalog_product": self.noodles, "quantity": 5}])
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 1)
        with self.assertRaises(salon.SalonError):
            self.sell([{"catalog_product": self.noodles, "quantity": 2}])

    def test_a_product_from_another_shop_is_refused(self):
        _, other = make_shop("other")
        theirs = make_product(other, "Rice bag", "50000", 5)
        with self.assertRaises(salon.SalonError):
            self.sell([{"catalog_product": theirs, "quantity": 1}])
        theirs.refresh_from_db()
        self.assertEqual(theirs.stock, 5)

    def test_a_switched_off_product_cannot_be_sold(self):
        self.oil.is_active = False
        self.oil.save()
        with self.assertRaises(salon.SalonError):
            self.sell([{"catalog_product": self.oil, "quantity": 1}])

    def test_the_sale_is_written_to_the_stock_log(self):
        self.sell([{"catalog_product": self.noodles, "quantity": 2}])
        move = InventoryMovement.objects.get(product=self.noodles)
        self.assertEqual((move.movement_type, move.quantity), (InventoryMovement.STOCK_OUT, 2))

    def test_stock_set_aside_for_the_online_shop_never_exceeds_the_shelf(self):
        self.noodles.smartmall_allocation = 9
        self.noodles.save()
        self.sell([{"catalog_product": self.noodles, "quantity": 4}])
        self.noodles.refresh_from_db()
        self.assertEqual((self.noodles.stock, self.noodles.smartmall_allocation), (6, 6))

    def test_a_free_text_product_line_still_works_and_touches_no_stock(self):
        job = salon.record_job(
            salon=self.shop, user=self.owner, lines=[{"product": "Loose sweets", "unit_price": "200", "quantity": 3}],
            payments=[{"method": "cash", "amount": "600"}],
        )
        self.assertEqual(job.total, Decimal("600.00"))
        self.assertFalse(InventoryMovement.objects.exists())


class VoidTest(Base):
    def test_voiding_a_sale_puts_the_stock_back_once(self):
        job = self.sell([{"catalog_product": self.noodles, "quantity": 3}])
        salon.void_job(job=job, user=self.owner, reason="Customer changed mind")
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 10)
        with self.assertRaises(salon.SalonError):
            salon.void_job(job=job, user=self.owner, reason="again")
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 10)

    def test_the_return_is_logged(self):
        job = self.sell([{"catalog_product": self.noodles, "quantity": 3}])
        salon.void_job(job=job, user=self.owner, reason="Wrong item")
        kinds = list(InventoryMovement.objects.filter(product=self.noodles).values_list("movement_type", flat=True))
        self.assertIn(InventoryMovement.STOCK_IN, kinds)


class LowStockAlertTest(Base):
    def test_the_owner_is_told_when_a_sale_takes_an_item_to_its_limit(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 7}])  # 10 -> 3, limit is 3
        note = Notification.objects.get(user=self.owner, event_type="inventory.low_stock")
        self.assertIn("Noodles carton", note.title + note.body)

    def test_no_alert_while_stock_is_comfortable(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 2}])
        self.assertFalse(Notification.objects.filter(event_type="inventory.low_stock").exists())

    def test_the_owner_is_not_told_twice_for_the_same_fall(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 7}])
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 1}])
        self.assertEqual(Notification.objects.filter(event_type="inventory.low_stock").count(), 1)

    def test_a_restock_lets_the_next_fall_speak_again(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 7}])
        salon.restock(salon=self.shop, product_id=self.noodles.pk, quantity=20, note="Delivery", user=self.owner)
        from apps.products.services.low_stock import check_low_stock
        check_low_stock(business=self.shop)
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.noodles, "quantity": 21}])
        self.assertEqual(Notification.objects.filter(event_type="inventory.low_stock").count(), 2)

    def test_another_shops_stock_does_not_alert_this_owner(self):
        other_owner, other = make_shop("other")
        make_product(other, "Rice bag", "50000", 1, threshold=5)
        with self.captureOnCommitCallbacks(execute=True):
            self.sell([{"catalog_product": self.oil, "quantity": 1}])
        self.assertFalse(Notification.objects.filter(user=other_owner).exists())


class StockManagementTest(Base):
    def test_restocking_adds_stock_and_is_logged(self):
        salon.restock(salon=self.shop, product_id=self.noodles.pk, quantity=15, note="Supplier delivery", user=self.owner)
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 25)
        self.assertTrue(InventoryMovement.objects.filter(product=self.noodles, movement_type=InventoryMovement.STOCK_IN).exists())

    def test_a_restock_must_be_at_least_one(self):
        with self.assertRaises(salon.SalonError):
            salon.restock(salon=self.shop, product_id=self.noodles.pk, quantity=0, note="", user=self.owner)

    def test_a_count_that_matches_needs_no_reason(self):
        salon.count_stock(salon=self.shop, product_id=self.noodles.pk, counted=10, reason="", user=self.owner)
        self.assertFalse(InventoryMovement.objects.exists())

    def test_a_count_that_differs_needs_a_reason_and_sets_the_stock(self):
        with self.assertRaises(salon.SalonError):
            salon.count_stock(salon=self.shop, product_id=self.noodles.pk, counted=8, reason="", user=self.owner)
        salon.count_stock(salon=self.shop, product_id=self.noodles.pk, counted=8, reason="Two cartons damaged", user=self.owner)
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 8)
        move = InventoryMovement.objects.get(product=self.noodles)
        self.assertEqual((move.movement_type, move.quantity), (InventoryMovement.ADJUSTMENT, -2))

    def test_a_shop_cannot_touch_another_shops_stock(self):
        _, other = make_shop("other")
        theirs = make_product(other, "Rice bag", "50000", 5)
        with self.assertRaises(salon.SalonError):
            salon.restock(salon=self.shop, product_id=theirs.pk, quantity=5, note="", user=self.owner)

    def test_the_activity_trail_records_stock_changes(self):
        salon.restock(salon=self.shop, product_id=self.noodles.pk, quantity=5, note="", user=self.owner)
        from apps.salon.models import ActivityEntry
        self.assertTrue(ActivityEntry.objects.filter(salon=self.shop, action="stock_in").exists())


class ReportTest(Base):
    def test_profit_takes_off_the_cost_of_the_goods(self):
        # 2 noodles: sold 13,000, cost 10,000. 1 oil: sold 4,000, cost 3,200.
        self.sell([{"catalog_product": self.noodles, "quantity": 2}, {"catalog_product": self.oil, "quantity": 1}])
        salon.add_expense(salon=self.shop, user=self.owner, amount="1000", category="power", description="Fuel", method="cash")
        r = salon.report(self.shop)
        self.assertEqual(r["takings"], Decimal("17000.00"))
        self.assertEqual(r["cost_of_goods"], Decimal("13200.00"))
        self.assertEqual(r["profit"], Decimal("2800.00"))  # 17000 - 13200 - 1000
        self.assertEqual(r["top_products"][0]["name"], "Noodles carton")

    def test_a_voided_sale_leaves_the_report(self):
        job = self.sell([{"catalog_product": self.noodles, "quantity": 2}])
        salon.void_job(job=job, user=self.owner, reason="Mistake")
        r = salon.report(self.shop)
        self.assertEqual((r["takings"], r["cost_of_goods"], r["profit"]), (Decimal("0.00"), Decimal("0.00"), Decimal("0.00")))


class OwnerApiTest(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(self.owner)

    def test_the_stock_list_shows_stock_cost_and_whether_it_is_low(self):
        self.noodles.stock = 2
        self.noodles.save()
        res = self.api.get("/api/salon/stock/")
        self.assertEqual(res.status_code, 200)
        rows = {r["name"]: r for r in res.data}
        self.assertTrue(rows["Noodles carton"]["is_low"])
        self.assertFalse(rows["Groundnut oil"]["is_low"])
        self.assertEqual(rows["Noodles carton"]["cost_price"], Decimal("5000.00"))

    def test_the_stock_list_can_be_searched_and_filtered_to_low_items(self):
        self.noodles.stock = 1
        self.noodles.save()
        self.assertEqual([r["name"] for r in self.api.get("/api/salon/stock/?q=oil").data], ["Groundnut oil"])
        self.assertEqual([r["name"] for r in self.api.get("/api/salon/stock/?low=1").data], ["Noodles carton"])

    def test_the_summary_counts_the_items_running_low(self):
        self.noodles.stock = 1
        self.noodles.save()
        self.assertEqual(self.api.get("/api/salon/summary/").data["low_stock"], 1)

    def test_a_sale_over_the_api_with_a_catalogue_product(self):
        res = self.api.post("/api/salon/jobs/", {
            "lines": [{"catalog_product": str(self.noodles.pk), "quantity": 2}],
            "payments": [{"method": "transfer", "amount": "13000", "reference": "NIP1"}],
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 8)

    def test_overselling_over_the_api_gives_a_clear_message(self):
        res = self.api.post("/api/salon/jobs/", {
            "lines": [{"catalog_product": str(self.noodles.pk), "quantity": 50}],
            "payments": [{"method": "cash", "amount": "325000"}],
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("only 10 left", res.data["detail"])

    def test_restock_count_and_limits_over_the_api(self):
        res = self.api.post(f"/api/salon/stock/{self.noodles.pk}/restock/", {"quantity": 5, "note": "Delivery"}, format="json")
        self.assertEqual((res.status_code, res.data["stock"]), (200, 15))
        res = self.api.post(f"/api/salon/stock/{self.noodles.pk}/count/", {"counted": 12}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.api.post(f"/api/salon/stock/{self.noodles.pk}/count/", {"counted": 12, "reason": "Spoiled"}, format="json")
        self.assertEqual((res.status_code, res.data["stock"]), (200, 12))
        res = self.api.patch(f"/api/salon/stock/{self.noodles.pk}/", {"low_stock_threshold": 4, "cost_price": "5100"}, format="json")
        self.assertEqual((res.status_code, res.data["low_stock_threshold"]), (200, 4))

    def test_another_shops_owner_cannot_reach_this_stock(self):
        other_owner, _ = make_shop("other")
        api = APIClient()
        api.force_authenticate(other_owner)
        self.assertEqual(api.post(f"/api/salon/stock/{self.noodles.pk}/restock/", {"quantity": 5}, format="json").status_code, 400)
        self.assertEqual([r["name"] for r in api.get("/api/salon/stock/").data], [])


class StaffSellTest(Base):
    def setUp(self):
        super().setUp()
        owner_api = APIClient()
        owner_api.force_authenticate(self.owner)
        owner_api.post(f"/api/salon/staff/{self.ada.pk}/login/", {"email": "ada@example.com", "password": "Sup3rSecret-pass"}, format="json")
        owner_api.patch(f"/api/salon/staff/{self.ada.pk}/", {"product_commission_percent": "2"}, format="json")
        self.ada.refresh_from_db()
        self.api = APIClient()
        self.api.force_authenticate(self.ada.user)

    def test_staff_see_products_and_stock_but_never_the_cost_price(self):
        res = self.api.get("/api/salon/my/catalog/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 2)
        self.assertNotIn("cost_price", res.data[0])
        self.assertIn("stock", res.data[0])

    def test_a_staff_sale_is_recorded_against_them_with_their_commission(self):
        res = self.api.post("/api/salon/my/sell/", {
            "lines": [{"catalog_product": str(self.noodles.pk), "quantity": 2}],
            "payments": [{"method": "cash", "amount": "13000"}],
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        line = JobLine.objects.get()
        self.assertEqual(line.staff_id, self.ada.pk)
        self.assertEqual(line.commission_amount, Decimal("260.00"))  # 2% of 13,000
        self.noodles.refresh_from_db()
        self.assertEqual(self.noodles.stock, 8)
        me = self.api.get("/api/salon/my/").data
        self.assertEqual(me["balance"]["owed"], Decimal("260.00"))

    def test_staff_cannot_change_the_price(self):
        res = self.api.post("/api/salon/my/sell/", {
            "lines": [{"catalog_product": str(self.noodles.pk), "quantity": 1, "unit_price": "1"}],
            "payments": [{"method": "cash", "amount": "6500"}],
        }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Job.objects.get().total, Decimal("6500.00"))

    def test_staff_cannot_sell_another_shops_product(self):
        _, other = make_shop("other")
        theirs = make_product(other, "Rice bag", "50000", 5)
        res = self.api.post("/api/salon/my/sell/", {
            "lines": [{"catalog_product": str(theirs.pk), "quantity": 1}],
            "payments": [{"method": "cash", "amount": "50000"}],
        }, format="json")
        self.assertEqual(res.status_code, 400)
        theirs.refresh_from_db()
        self.assertEqual(theirs.stock, 5)

    def test_overselling_is_refused_for_staff_too(self):
        res = self.api.post("/api/salon/my/sell/", {
            "lines": [{"catalog_product": str(self.noodles.pk), "quantity": 99}],
            "payments": [{"method": "cash", "amount": "643500"}],
        }, format="json")
        self.assertEqual(res.status_code, 400)

    def test_staff_cannot_use_the_owner_stock_or_void_endpoints(self):
        self.assertEqual(self.api.get("/api/salon/stock/").status_code, 403)
        self.assertEqual(self.api.post(f"/api/salon/stock/{self.noodles.pk}/restock/", {"quantity": 5}, format="json").status_code, 403)

    def test_the_owner_is_not_a_staff_member_so_cannot_use_the_staff_sell_endpoint(self):
        owner_api = APIClient()
        owner_api.force_authenticate(self.owner)
        self.assertEqual(owner_api.post("/api/salon/my/sell/", {"lines": [], "payments": []}, format="json").status_code, 403)

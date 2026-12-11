"""The receptionist: she can sell and choose staff, and can never see commission or change a record."""
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.businesses.choices import BusinessCategory
from apps.salon import services as salon
from apps.salon.models import ActivityEntry, FrontDesk, Job, Service, Staff, StaffCommission
from apps.salon.tests.test_shop_till import make_product, make_shop
from apps.users.models import User, UserRole

PASSWORD = "Sup3rSecret-pass"


class Base(TestCase):
    def setUp(self):
        self.owner, self.shop = make_shop("glow", BusinessCategory.SALON_SPA)
        self.ada = Staff.objects.create(salon=self.shop, name="Ada", role="Stylist")
        StaffCommission.objects.create(staff=self.ada, service=None, percent=Decimal("40"))
        self.braids = Service.objects.create(salon=self.shop, name="Braids", price=Decimal("15000.00"))
        self.cream = make_product(self.shop, "Hair cream", "3500", 10, cost="2000")
        self.owner_api = APIClient()
        self.owner_api.force_authenticate(self.owner)
        res = self.owner_api.post("/api/salon/desk-users/", {"name": "Chioma Eze", "email": "chioma@example.com", "password": PASSWORD}, format="json")
        assert res.status_code == 201, res.data
        self.desk = FrontDesk.objects.get(salon=self.shop)
        self.api = APIClient()
        self.api.force_authenticate(self.desk.user)

    def sell(self, lines=None, payments=None):
        lines = lines or [{"service": str(self.braids.pk), "staff": str(self.ada.pk)}]
        payments = payments or [{"method": "cash", "amount": "15000"}]
        return self.api.post("/api/salon/desk/sell/", {"lines": lines, "payments": payments}, format="json")


class OwnerManagesLoginsTest(Base):
    def test_the_owner_creates_a_receptionist_with_her_own_login(self):
        self.assertEqual(self.desk.user.role, UserRole.SALON_FRONTDESK)
        self.assertTrue(self.desk.user.check_password(PASSWORD))

    def test_a_weak_password_or_taken_email_is_refused(self):
        res = self.owner_api.post("/api/salon/desk-users/", {"name": "X", "email": "x@example.com", "password": "12345678"}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.owner_api.post("/api/salon/desk-users/", {"name": "X", "email": self.owner.email, "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_the_owner_can_list_reset_and_remove_a_receptionist(self):
        self.assertEqual([r["name"] for r in self.owner_api.get("/api/salon/desk-users/").data], ["Chioma Eze"])
        res = self.owner_api.post(f"/api/salon/desk-users/{self.desk.pk}/login/", {"email": "chioma@example.com", "password": "An0ther-Secret-pw"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.desk.user.refresh_from_db()
        self.assertTrue(self.desk.user.check_password("An0ther-Secret-pw"))
        self.assertEqual(self.owner_api.delete(f"/api/salon/desk-users/{self.desk.pk}/").status_code, 204)
        self.desk.user.refresh_from_db()
        self.assertFalse(self.desk.user.is_active)
        self.assertEqual(self.owner_api.get("/api/salon/desk-users/").data, [])

    def test_another_owner_cannot_reach_this_receptionist(self):
        other_owner, _ = make_shop("other")
        other = APIClient()
        other.force_authenticate(other_owner)
        self.assertEqual(other.delete(f"/api/salon/desk-users/{self.desk.pk}/").status_code, 404)
        self.assertEqual(other.get("/api/salon/desk-users/").data, [])

    def test_the_activity_trail_records_it(self):
        self.assertTrue(ActivityEntry.objects.filter(salon=self.shop, action="frontdesk_added").exists())


class DeskCanSellTest(Base):
    def test_she_can_see_staff_names_services_and_products(self):
        staff = self.api.get("/api/salon/desk/staff/").data
        self.assertEqual([s["name"] for s in staff], ["Ada"])
        self.assertEqual(self.api.get("/api/salon/desk/services/").data[0]["name"], "Braids")
        products = self.api.get("/api/salon/desk/catalog/").data
        self.assertEqual(products[0]["name"], "Hair cream")
        self.assertNotIn("cost_price", products[0])

    def test_she_can_ring_up_a_service_and_choose_who_did_it(self):
        res = self.sell()
        self.assertEqual(res.status_code, 201, res.data)
        job = Job.objects.get()
        self.assertEqual(job.recorded_by_id, self.desk.user_id)
        self.assertEqual(job.lines.get().staff_id, self.ada.pk)
        # The owner still sees Ada's commission as usual.
        self.assertEqual(job.lines.get().commission_amount, Decimal("6000.00"))

    def test_a_service_needs_a_staff_member(self):
        res = self.sell(lines=[{"service": str(self.braids.pk)}])
        self.assertEqual(res.status_code, 400)

    def test_she_can_sell_a_product_and_it_comes_off_the_stock(self):
        res = self.sell(lines=[{"catalog_product": str(self.cream.pk), "quantity": 2}], payments=[{"method": "transfer", "amount": "7000"}])
        self.assertEqual(res.status_code, 201, res.data)
        self.cream.refresh_from_db()
        self.assertEqual(self.cream.stock, 8)

    def test_she_can_split_the_payment_but_it_must_add_up(self):
        ok = self.sell(payments=[{"method": "cash", "amount": "10000"}, {"method": "transfer", "amount": "5000"}])
        self.assertEqual(ok.status_code, 201)
        bad = self.sell(payments=[{"method": "cash", "amount": "100"}])
        self.assertEqual(bad.status_code, 400)

    def test_she_cannot_set_her_own_price(self):
        res = self.api.post("/api/salon/desk/sell/", {
            "lines": [{"service": str(self.braids.pk), "staff": str(self.ada.pk), "unit_price": "1"}],
            "payments": [{"method": "cash", "amount": "15000"}],
        }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Job.objects.get().total, Decimal("15000.00"))

    def test_she_cannot_use_another_shops_staff_service_or_product(self):
        _, other = make_shop("other")
        their_staff = Staff.objects.create(salon=other, name="Zed")
        their_product = make_product(other, "Rice", "100", 5)
        self.assertEqual(self.sell(lines=[{"service": str(self.braids.pk), "staff": str(their_staff.pk)}]).status_code, 400)
        self.assertEqual(self.sell(lines=[{"catalog_product": str(their_product.pk)}]).status_code, 400)


class DeskCannotSeeOrChangeTest(Base):
    def test_what_she_sees_never_includes_commission(self):
        self.sell()
        sales = self.api.get("/api/salon/desk/sales/").data
        self.assertEqual(len(sales), 1)
        text = str(sales)
        self.assertNotIn("commission", text)
        self.assertEqual(sales[0]["lines"][0]["staff_name"], "Ada")
        self.assertNotIn("commission", str(self.api.get("/api/salon/desk/").data))
        self.assertNotIn("commission", str(self.api.get("/api/salon/desk/staff/").data))

    def test_she_sees_only_the_sales_she_rang_up_herself(self):
        salon.record_job(salon=self.shop, user=self.owner, lines=[{"service": self.braids, "staff": self.ada}], payments=[{"method": "cash", "amount": "15000"}])
        self.assertEqual(self.api.get("/api/salon/desk/sales/").data, [])
        self.sell()
        self.assertEqual(len(self.api.get("/api/salon/desk/sales/").data), 1)

    def test_every_owner_endpoint_is_closed_to_her(self):
        self.sell()
        job = Job.objects.get()
        for method, url in [
            ("get", "/api/salon/summary/"), ("get", "/api/salon/jobs/"), ("get", "/api/salon/report/"),
            ("get", "/api/salon/staff/"), ("get", "/api/salon/pay/"), ("get", "/api/salon/activity/"),
            ("get", "/api/salon/stock/"), ("get", "/api/salon/close/"), ("get", "/api/salon/expenses/"),
            ("get", "/api/salon/desk-users/"), ("get", "/api/salon/my/"),
            ("post", f"/api/salon/jobs/{job.pk}/void/"), ("post", "/api/salon/jobs/"), ("post", "/api/salon/close/"),
            ("post", "/api/salon/expenses/"), ("post", "/api/salon/pay/"), ("post", "/api/salon/staff/"),
            ("patch", f"/api/salon/stock/{self.cream.pk}/"), ("post", f"/api/salon/stock/{self.cream.pk}/restock/"),
            ("put", f"/api/salon/staff/{self.ada.pk}/commissions/"), ("delete", f"/api/salon/staff/{self.ada.pk}/"),
            ("get", f"/api/salon/staff/{self.ada.pk}/commissions/"),
        ]:
            res = getattr(self.api, method)(url, {}, format="json") if method != "get" else self.api.get(url)
            self.assertEqual(res.status_code, 403, f"{method} {url} gave {res.status_code}")
        job.refresh_from_db()
        self.assertEqual(job.status, "done")

    def test_there_is_no_way_for_her_to_void_or_edit_a_sale(self):
        self.sell()
        job = Job.objects.get()
        self.assertEqual(self.api.post(f"/api/salon/jobs/{job.pk}/void/", {"reason": "x"}, format="json").status_code, 403)
        self.assertEqual(self.api.patch(f"/api/salon/jobs/{job.pk}/", {"total": "1"}, format="json").status_code, 404)

    def test_a_removed_receptionist_loses_access(self):
        self.owner_api.delete(f"/api/salon/desk-users/{self.desk.pk}/")
        self.assertEqual(self.api.get("/api/salon/desk/").status_code, 403)

    def test_the_owner_and_staff_logins_cannot_use_the_desk(self):
        self.assertEqual(self.owner_api.get("/api/salon/desk/").status_code, 403)
        self.owner_api.post(f"/api/salon/staff/{self.ada.pk}/login/", {"email": "ada@example.com", "password": PASSWORD}, format="json")
        self.ada.refresh_from_db()
        staff_api = APIClient()
        staff_api.force_authenticate(self.ada.user)
        self.assertEqual(staff_api.get("/api/salon/desk/").status_code, 403)
        self.assertEqual(staff_api.post("/api/salon/desk/sell/", {}, format="json").status_code, 403)

    def test_a_customer_cannot_use_the_desk(self):
        customer = User.objects.create_user(email="c@example.com", password=PASSWORD)
        api = APIClient()
        api.force_authenticate(customer)
        self.assertEqual(api.get("/api/salon/desk/").status_code, 403)


class PriceEditTest(Base):
    def test_the_owner_can_change_a_product_price_and_it_is_logged(self):
        res = self.owner_api.patch(f"/api/salon/stock/{self.cream.pk}/", {"price": "4200"}, format="json")
        self.assertEqual((res.status_code, res.data["price"]), (200, Decimal("4200.00")))
        self.cream.refresh_from_db()
        self.assertEqual(self.cream.price, Decimal("4200.00"))
        self.assertTrue(ActivityEntry.objects.filter(salon=self.shop, action="price_changed").exists())

    def test_old_sales_keep_the_price_they_were_sold_at(self):
        job = salon.record_job(
            salon=self.shop, user=self.owner, lines=[{"catalog_product": self.cream, "quantity": 1}],
            payments=[{"method": "cash", "amount": "3500"}],
        )
        self.owner_api.patch(f"/api/salon/stock/{self.cream.pk}/", {"price": "9999"}, format="json")
        self.assertEqual(Job.objects.get(pk=job.pk).total, Decimal("3500.00"))

    def test_a_negative_price_is_refused(self):
        self.assertEqual(self.owner_api.patch(f"/api/salon/stock/{self.cream.pk}/", {"price": "-5"}, format="json").status_code, 400)


class CategoryTest(TestCase):
    def test_beauty_is_split_in_two(self):
        values = dict(BusinessCategory.choices)
        self.assertEqual(values["beauty_hair"], "Beauty & Hair")
        self.assertEqual(values["salon_spa"], "Salon & Spa")
        self.assertNotIn("beauty", values)

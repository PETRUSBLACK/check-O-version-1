from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.salon import services as salon
from apps.salon.models import ActivityEntry, Job, Service, Staff, StaffCommission
from apps.salon.tests.test_salon import Base, make_salon
from apps.users.models import User, UserRole


class StaffPayTest(Base):
    def test_balance_is_earned_minus_paid(self):
        self.job()                                   # Ada earns 7500
        self.assertEqual(salon.staff_balance(self.ada), {"earned": Decimal("7500.00"), "paid": Decimal("0.00"), "owed": Decimal("7500.00")})
        salon.pay_staff(salon=self.shop, staff=self.ada, amount="5000", method="cash", note="", user=self.owner)
        self.assertEqual(salon.staff_balance(self.ada)["owed"], Decimal("2500.00"))

    def test_cannot_pay_more_than_is_owed(self):
        self.job()
        with self.assertRaisesMessage(salon.SalonError, "cannot pay more"):
            salon.pay_staff(salon=self.shop, staff=self.ada, amount="7501", method="cash", note="", user=self.owner)

    def test_a_voided_sale_reduces_what_is_owed(self):
        job = self.job()
        salon.void_job(job=job, user=self.owner, reason="Mistake")
        self.assertEqual(salon.staff_balance(self.ada)["owed"], Decimal("0.00"))

    def test_paying_needs_a_positive_amount_and_a_valid_method(self):
        self.job()
        with self.assertRaises(salon.SalonError):
            salon.pay_staff(salon=self.shop, staff=self.ada, amount="0", method="cash", note="", user=self.owner)
        with self.assertRaises(salon.SalonError):
            salon.pay_staff(salon=self.shop, staff=self.ada, amount="100", method="gold", note="", user=self.owner)

    def test_you_cannot_pay_another_salons_staff(self):
        _, other = make_salon("rival")
        stranger = Staff.objects.create(salon=other, name="Stranger")
        with self.assertRaisesMessage(salon.SalonError, "different salon"):
            salon.pay_staff(salon=self.shop, staff=stranger, amount="100", method="cash", note="", user=self.owner)


class ExpenseTest(Base):
    def test_add_and_void(self):
        e = salon.add_expense(salon=self.shop, user=self.owner, amount="5000", category="rent", description="Shop rent", method="transfer")
        self.assertEqual(e.amount, Decimal("5000.00"))
        salon.void_expense(expense=e, user=self.owner, reason="Entered twice")
        e.refresh_from_db()
        self.assertEqual(e.status, "void")
        with self.assertRaisesMessage(salon.SalonError, "already voided"):
            salon.void_expense(expense=e, user=self.owner, reason="again")

    def test_future_dates_and_bad_input_are_refused(self):
        tomorrow = salon.today_lagos() + timedelta(days=1)
        with self.assertRaisesMessage(salon.SalonError, "future"):
            salon.add_expense(salon=self.shop, user=self.owner, amount="10", category="rent", description="", method="cash", spent_on=tomorrow)
        with self.assertRaises(salon.SalonError):
            salon.add_expense(salon=self.shop, user=self.owner, amount="0", category="rent", description="", method="cash")
        with self.assertRaises(salon.SalonError):
            salon.add_expense(salon=self.shop, user=self.owner, amount="10", category="nonsense", description="", method="cash")


class DailyCloseTest(Base):
    def test_expected_cash_is_sales_minus_cash_spent_and_cash_paid_to_staff(self):
        self.job()                                                                              # 15000 cash
        self.job(lines=[{"service": self.wash, "staff": self.bola}], payments=[{"method": "transfer", "amount": "2000"}])
        salon.add_expense(salon=self.shop, user=self.owner, amount="3000", category="stock", description="", method="cash")
        salon.add_expense(salon=self.shop, user=self.owner, amount="9000", category="rent", description="", method="transfer")
        salon.pay_staff(salon=self.shop, staff=self.ada, amount="2000", method="cash", note="", user=self.owner)
        pre = salon.close_preview(self.shop)
        self.assertEqual(pre["cash_sales"], Decimal("15000.00"))
        self.assertEqual(pre["expected_cash"], Decimal("10000.00"))      # 15000 - 3000 - 2000
        self.assertEqual(pre["transfer_to_check"], Decimal("2000.00"))

    def test_a_voided_sale_is_not_in_expected_cash(self):
        gone = self.job()
        salon.void_job(job=gone, user=self.owner, reason="Mistake")
        self.assertEqual(salon.close_preview(self.shop)["expected_cash"], Decimal("0.00"))

    def test_closing_with_matching_cash(self):
        self.job()
        close = salon.close_day(salon=self.shop, user=self.owner, day=None, counted_cash="15000")
        self.assertEqual(close.difference, Decimal("0.00"))

    def test_a_difference_needs_a_reason(self):
        self.job()
        with self.assertRaisesMessage(salon.SalonError, "short by"):
            salon.close_day(salon=self.shop, user=self.owner, day=None, counted_cash="14000")
        close = salon.close_day(salon=self.shop, user=self.owner, day=None, counted_cash="14000", note="Gave change to a supplier")
        self.assertEqual(close.difference, Decimal("-1000.00"))

    def test_closing_twice_updates_the_same_day(self):
        self.job()
        salon.close_day(salon=self.shop, user=self.owner, day=None, counted_cash="15000")
        salon.close_day(salon=self.shop, user=self.owner, day=None, counted_cash="15000")
        from apps.salon.models import DailyClose
        self.assertEqual(DailyClose.objects.count(), 1)

    def test_a_future_day_cannot_be_closed(self):
        with self.assertRaises(salon.SalonError):
            salon.close_day(salon=self.shop, user=self.owner, day=salon.today_lagos() + timedelta(days=1), counted_cash="0")


class ReportTest(Base):
    def test_profit_is_takings_minus_commission_minus_expenses(self):
        self.job()                                                                                # 15000, Ada 7500
        self.job(lines=[{"service": self.wash, "staff": self.bola}], payments=[{"method": "transfer", "amount": "2000"}])   # Bola 600
        salon.add_expense(salon=self.shop, user=self.owner, amount="3000", category="stock", description="", method="cash")
        r = salon.report(self.shop)
        self.assertEqual(r["takings"], Decimal("17000.00"))
        self.assertEqual(r["commission"], Decimal("8100.00"))
        self.assertEqual(r["salon_keeps"], Decimal("8900.00"))
        self.assertEqual(r["expenses"], Decimal("3000.00"))
        self.assertEqual(r["profit"], Decimal("5900.00"))
        self.assertEqual(r["top_services"][0]["name"], "Braids")

    def test_voided_things_are_left_out(self):
        gone = self.job()
        salon.void_job(job=gone, user=self.owner, reason="Mistake")
        e = salon.add_expense(salon=self.shop, user=self.owner, amount="3000", category="stock", description="", method="cash")
        salon.void_expense(expense=e, user=self.owner, reason="Mistake")
        r = salon.report(self.shop)
        self.assertEqual((r["takings"], r["expenses"], r["profit"]), (Decimal("0.00"), Decimal("0.00"), Decimal("0.00")))

    def test_a_bad_range_is_refused(self):
        with self.assertRaises(salon.SalonError):
            salon.report(self.shop, salon.today_lagos(), salon.today_lagos() - timedelta(days=1))


class ActivityTest(Base):
    def test_important_changes_leave_a_trail(self):
        api = APIClient()
        api.force_authenticate(self.owner)
        api.put(f"/api/salon/staff/{self.bola.pk}/commissions/", {"default_percent": "35"}, format="json")
        api.patch("/api/salon/profile/", {"cash_allowed": False}, format="json")
        api.patch(f"/api/salon/services/{self.braids.pk}/", {"price": "16000"}, format="json")
        actions = set(ActivityEntry.objects.values_list("action", flat=True))
        self.assertTrue({"rates_changed", "cash_setting", "price_changed"} <= actions)

    def test_voids_and_pay_are_logged(self):
        job = self.job()
        salon.void_job(job=job, user=self.owner, reason="Mistake")
        self.job()
        salon.pay_staff(salon=self.shop, staff=self.ada, amount="100", method="cash", note="", user=self.owner)
        actions = set(ActivityEntry.objects.values_list("action", flat=True))
        self.assertTrue({"sale_voided", "staff_paid"} <= actions)


class StaffLoginTest(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(self.owner)

    def give(self, staff=None, email="ada@example.com", password="Sup3rSecret-pass"):
        staff = staff or self.ada
        return self.api.post(f"/api/salon/staff/{staff.pk}/login/", {"email": email, "password": password}, format="json")

    def test_the_owner_can_give_a_login(self):
        res = self.give()
        self.assertEqual(res.status_code, 201, res.data)
        self.ada.refresh_from_db()
        self.assertEqual(self.ada.user.role, UserRole.SALON_STAFF)
        self.assertTrue(self.ada.user.check_password("Sup3rSecret-pass"))

    def test_a_weak_password_or_taken_email_is_refused(self):
        self.assertEqual(self.give(password="12345678").status_code, 400)
        self.assertEqual(self.give(email=self.owner.email).status_code, 400)

    def test_giving_a_login_again_resets_the_password(self):
        self.give()
        self.give(password="An0ther-Good-pass")
        self.ada.refresh_from_db()
        self.assertTrue(self.ada.user.check_password("An0ther-Good-pass"))

    def test_a_removed_staff_member_can_no_longer_sign_in(self):
        self.give()
        self.api.delete(f"/api/salon/staff/{self.ada.pk}/")
        self.ada.refresh_from_db()
        self.assertFalse(self.ada.user.is_active)

    def test_a_login_cannot_be_given_to_another_salons_staff(self):
        _, other = make_salon("rival")
        stranger = Staff.objects.create(salon=other, name="Stranger")
        self.assertEqual(self.give(staff=stranger).status_code, 404)


class StaffDashboardTest(Base):
    def setUp(self):
        super().setUp()
        owner_api = APIClient()
        owner_api.force_authenticate(self.owner)
        owner_api.post(f"/api/salon/staff/{self.ada.pk}/login/", {"email": "ada@example.com", "password": "Sup3rSecret-pass"}, format="json")
        owner_api.post(f"/api/salon/staff/{self.bola.pk}/login/", {"email": "bola@example.com", "password": "Sup3rSecret-pass"}, format="json")
        self.ada.refresh_from_db()
        self.bola.refresh_from_db()
        self.ada_api, self.bola_api = APIClient(), APIClient()
        self.ada_api.force_authenticate(self.ada.user)
        self.bola_api.force_authenticate(self.bola.user)

    def test_a_staff_member_sees_only_their_own_jobs_and_balance(self):
        self.job()                                                                                # Ada braids 7500
        self.job(lines=[{"service": self.wash, "staff": self.bola}])                              # Bola wash 600
        res = self.ada_api.get("/api/salon/my/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["balance"]["owed"], Decimal("7500.00"))
        self.assertEqual(res.data["today"]["commission"], Decimal("7500.00"))
        self.assertEqual([r["description"] for r in res.data["recent"]], ["Braids"])
        res = self.bola_api.get("/api/salon/my/")
        self.assertEqual(res.data["balance"]["owed"], Decimal("600.00"))
        self.assertEqual([r["description"] for r in res.data["recent"]], ["Wash"])

    def test_the_balance_drops_when_the_owner_pays(self):
        self.job()
        salon.pay_staff(salon=self.shop, staff=self.ada, amount="3000", method="cash", note="", user=self.owner)
        res = self.ada_api.get("/api/salon/my/")
        self.assertEqual(res.data["balance"]["owed"], Decimal("4500.00"))
        self.assertEqual(len(res.data["payouts"]), 1)

    def test_a_staff_member_cannot_use_any_owner_screen(self):
        self.job()
        for path in ("/api/salon/staff/", "/api/salon/summary/", "/api/salon/report/", "/api/salon/pay/", "/api/salon/jobs/",
                     "/api/salon/expenses/", "/api/salon/close/", "/api/salon/activity/", "/api/salon/profile/"):
            self.assertEqual(self.ada_api.get(path).status_code, 403, path)
        res = self.ada_api.put(f"/api/salon/staff/{self.ada.pk}/commissions/", {"default_percent": "99"}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_the_owner_and_shoppers_cannot_use_the_staff_screen(self):
        owner_api = APIClient()
        owner_api.force_authenticate(self.owner)
        self.assertEqual(owner_api.get("/api/salon/my/").status_code, 403)
        shopper = User.objects.create_user(email="shopper@example.com", password="testpass12345")
        api = APIClient()
        api.force_authenticate(shopper)
        self.assertEqual(api.get("/api/salon/my/").status_code, 403)

    def test_a_removed_staff_member_loses_access(self):
        owner_api = APIClient()
        owner_api.force_authenticate(self.owner)
        owner_api.delete(f"/api/salon/staff/{self.ada.pk}/")
        self.assertEqual(self.ada_api.get("/api/salon/my/").status_code, 403)

    def test_a_staff_member_cannot_register_themselves_as_staff(self):
        res = APIClient().post("/api/auth/register/", {
            "email": "sneaky@example.com", "password": "Sup3rSecret-pass", "first_name": "S", "last_name": "N", "role": "salon_staff",
        }, format="json")
        self.assertEqual(res.status_code, 400)


class PhaseTwoApiTest(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(self.owner)

    def test_close_endpoints(self):
        self.job()
        res = self.api.get("/api/salon/close/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["expected_cash"], Decimal("15000.00"))
        res = self.api.post("/api/salon/close/", {"counted_cash": "14000"}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.api.post("/api/salon/close/", {"counted_cash": "14000", "note": "Change"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(self.api.get("/api/salon/close/").data["closed"]["difference"], Decimal("-1000.00"))

    def test_expense_endpoints(self):
        res = self.api.post("/api/salon/expenses/", {"amount": "2500", "category": "power", "description": "Fuel", "method": "cash"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(self.api.get("/api/salon/expenses/").data), 1)
        res = self.api.post(f"/api/salon/expenses/{res.data['id']}/void/", {"reason": "Wrong"}, format="json")
        self.assertEqual(res.status_code, 200)

    def test_pay_and_report_endpoints(self):
        self.job()
        res = self.api.get("/api/salon/pay/")
        self.assertEqual(res.data["total_owed"], Decimal("7500.00"))
        res = self.api.post("/api/salon/pay/", {"staff": str(self.ada.pk), "amount": "2500", "method": "transfer"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(self.api.get("/api/salon/pay/").data["total_owed"], Decimal("5000.00"))
        self.assertEqual(self.api.get("/api/salon/report/").data["takings"], Decimal("15000.00"))
        self.assertEqual(self.api.get("/api/salon/report/?from=nonsense").status_code, 400)

    def test_another_salon_cannot_see_these(self):
        self.job()
        rival_owner, _ = make_salon("rival")
        rival = APIClient()
        rival.force_authenticate(rival_owner)
        self.assertEqual(rival.get("/api/salon/report/").data["takings"], Decimal("0.00"))
        self.assertEqual(rival.get("/api/salon/pay/").data["total_owed"], Decimal("0.00"))
        self.assertEqual(rival.get("/api/salon/activity/").data, [])

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.businesses.choices import BusinessCategory, BusinessStatus
from apps.businesses.models import Business
from apps.salon import services as salon
from apps.salon.models import Job, JobStatus, Service, Staff, StaffCommission
from apps.users.models import User, UserRole


def make_salon(slug):
    owner = User.objects.create_user(email=f"{slug}@example.com", password="testpass12345", role=UserRole.VENDOR)
    shop = Business.objects.create(
        owner=owner, name=slug.title(), slug=slug, legal_name=slug.title() + " Ltd",
        registration_number="RC" + slug[:6].upper(), status=BusinessStatus.APPROVED,
        category=BusinessCategory.SALON_SPA,
    )
    return owner, shop


class Base(TestCase):
    def setUp(self):
        self.owner, self.shop = make_salon("glow")
        self.ada = Staff.objects.create(salon=self.shop, name="Ada")
        self.bola = Staff.objects.create(salon=self.shop, name="Bola")
        self.braids = Service.objects.create(salon=self.shop, name="Braids", price=Decimal("15000.00"))
        self.wash = Service.objects.create(salon=self.shop, name="Wash", price=Decimal("2000.00"))
        # Ada: 40% by default, 50% on braids. Bola: 30% on everything.
        StaffCommission.objects.create(staff=self.ada, service=None, percent=Decimal("40"))
        StaffCommission.objects.create(staff=self.ada, service=self.braids, percent=Decimal("50"))
        StaffCommission.objects.create(staff=self.bola, service=None, percent=Decimal("30"))

    def job(self, lines=None, payments=None, **kw):
        lines = lines or [{"service": self.braids, "staff": self.ada}]
        total = sum(
            Decimal(l["unit_price"] if "unit_price" in l else l["service"].price) * l.get("quantity", 1) for l in lines
        )
        payments = payments or [{"method": "cash", "amount": total}]
        return salon.record_job(salon=self.shop, user=self.owner, lines=lines, payments=payments, **kw)


class CommissionTest(Base):
    def test_a_specific_service_rate_wins_over_the_default(self):
        self.assertEqual(salon.commission_percent(self.ada, self.braids), Decimal("50"))

    def test_other_services_use_the_staff_default(self):
        self.assertEqual(salon.commission_percent(self.ada, self.wash), Decimal("40"))

    def test_no_rate_set_means_no_commission(self):
        cara = Staff.objects.create(salon=self.shop, name="Cara")
        self.assertEqual(salon.commission_percent(cara, self.braids), Decimal("0"))

    def test_the_commission_is_worked_out_and_stored_on_the_job(self):
        job = self.job()
        line = job.lines.get()
        self.assertEqual(line.commission_percent, Decimal("50.00"))
        self.assertEqual(line.commission_amount, Decimal("7500.00"))

    def test_changing_a_rate_later_does_not_rewrite_old_jobs(self):
        job = self.job()
        StaffCommission.objects.filter(staff=self.ada, service=self.braids).update(percent=Decimal("10"))
        self.assertEqual(job.lines.get().commission_amount, Decimal("7500.00"))

    def test_a_product_earns_no_commission_by_default(self):
        job = self.job(lines=[{"product": "Hair cream", "unit_price": "3500", "staff": self.ada}])
        self.assertEqual(job.lines.get().commission_amount, Decimal("0.00"))

    def test_a_product_rate_applies_when_the_owner_sets_one(self):
        self.ada.product_commission_percent = Decimal("10")
        self.ada.save()
        job = self.job(lines=[{"product": "Hair cream", "unit_price": "3500", "staff": self.ada}])
        self.assertEqual(job.lines.get().commission_amount, Decimal("350.00"))

    def test_service_and_product_on_one_visit(self):
        job = self.job(lines=[
            {"service": self.braids, "staff": self.ada},
            {"product": "Extensions", "unit_price": "4000", "staff": None},
        ])
        self.assertEqual(job.total, Decimal("19000.00"))
        self.assertEqual(sum(l.commission_amount for l in job.lines.all()), Decimal("7500.00"))


class TillRulesTest(Base):
    def test_payments_must_add_up_to_the_total(self):
        with self.assertRaisesMessage(salon.SalonError, "add up to"):
            self.job(payments=[{"method": "cash", "amount": "14000"}])

    def test_a_split_payment_is_accepted(self):
        job = self.job(payments=[{"method": "cash", "amount": "10000"}, {"method": "transfer", "amount": "5000", "reference": "T1"}])
        self.assertEqual(job.payments.count(), 2)

    def test_cash_can_be_switched_off(self):
        profile = salon.salon_profile(self.shop)
        profile.cash_allowed = False
        profile.save()
        with self.assertRaisesMessage(salon.SalonError, "does not accept cash"):
            self.job()
        job = self.job(payments=[{"method": "transfer", "amount": "15000"}])
        self.assertEqual(job.status, JobStatus.DONE)

    def test_a_service_needs_someone_to_have_done_it(self):
        with self.assertRaisesMessage(salon.SalonError, "Choose who did"):
            self.job(lines=[{"service": self.braids}], payments=[{"method": "cash", "amount": "15000"}])

    def test_staff_from_another_salon_are_refused(self):
        _, other = make_salon("rival")
        stranger = Staff.objects.create(salon=other, name="Stranger")
        with self.assertRaisesMessage(salon.SalonError, "different salon"):
            self.job(lines=[{"service": self.braids, "staff": stranger}])

    def test_an_inactive_staff_member_cannot_be_used(self):
        self.ada.is_active = False
        self.ada.save()
        with self.assertRaisesMessage(salon.SalonError, "no longer active"):
            self.job()

    def test_the_price_can_be_lowered_for_a_discount(self):
        job = self.job(lines=[{"service": self.braids, "staff": self.ada, "unit_price": "12000"}])
        self.assertEqual(job.total, Decimal("12000.00"))
        self.assertEqual(job.lines.get().commission_amount, Decimal("6000.00"))

    def test_an_empty_job_is_refused(self):
        with self.assertRaises(salon.SalonError):
            salon.record_job(salon=self.shop, user=self.owner, lines=[], payments=[{"method": "cash", "amount": "1"}])

    def test_a_voided_job_stays_on_record_with_a_reason(self):
        job = self.job()
        salon.void_job(job=job, user=self.owner, reason="Wrong customer")
        job.refresh_from_db()
        self.assertEqual(job.status, JobStatus.VOID)
        self.assertEqual(job.void_reason, "Wrong customer")
        self.assertEqual(Job.objects.count(), 1)

    def test_a_void_needs_a_reason_and_cannot_happen_twice(self):
        job = self.job()
        with self.assertRaises(salon.SalonError):
            salon.void_job(job=job, user=self.owner, reason=" ")
        salon.void_job(job=job, user=self.owner, reason="Mistake")
        with self.assertRaisesMessage(salon.SalonError, "already voided"):
            salon.void_job(job=job, user=self.owner, reason="Mistake")


class SummaryTest(Base):
    def test_the_day_adds_up_by_method_and_by_staff(self):
        self.job()                                                                       # 15000 cash, Ada 7500
        self.job(lines=[{"service": self.wash, "staff": self.bola}],
                 payments=[{"method": "transfer", "amount": "2000"}])                    # Bola 600
        out = salon.day_summary(self.shop)
        self.assertEqual(out["jobs"], 2)
        self.assertEqual(out["total"], Decimal("17000.00"))
        self.assertEqual(out["by_method"]["cash"], Decimal("15000.00"))
        self.assertEqual(out["by_method"]["transfer"], Decimal("2000.00"))
        self.assertEqual(out["commission_owed_to_staff"], Decimal("8100.00"))
        self.assertEqual(out["salon_keeps"], Decimal("8900.00"))
        by_name = {r["name"]: r for r in out["staff"]}
        self.assertEqual(by_name["Ada"]["commission"], Decimal("7500.00"))
        self.assertEqual(by_name["Bola"]["commission"], Decimal("600.00"))

    def test_voided_jobs_do_not_count(self):
        keep = self.job()
        gone = self.job()
        salon.void_job(job=gone, user=self.owner, reason="Mistake")
        out = salon.day_summary(self.shop)
        self.assertEqual(out["jobs"], 1)
        self.assertEqual(out["total"], keep.total)

    def test_another_days_jobs_are_not_in_today(self):
        old = self.job()
        Job.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        self.assertEqual(salon.day_summary(self.shop)["jobs"], 0)


class ApiTest(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(self.owner)

    def test_the_owner_can_add_staff_and_services(self):
        res = self.api.post("/api/salon/staff/", {"name": "Dayo", "role": "Barber"}, format="json")
        self.assertEqual(res.status_code, 201)
        res = self.api.post("/api/salon/services/", {"name": "Haircut", "price": "3000", "duration_minutes": 30}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Service.objects.filter(salon=self.shop, name="Haircut").count(), 1)

    def test_removing_staff_only_switches_them_off(self):
        res = self.api.delete(f"/api/salon/staff/{self.ada.pk}/")
        self.assertEqual(res.status_code, 204)
        self.ada.refresh_from_db()
        self.assertFalse(self.ada.is_active)
        names = [s["name"] for s in self.api.get("/api/salon/staff/").data]
        self.assertNotIn("Ada", names)

    def test_rates_are_set_per_staff_member(self):
        res = self.api.put(f"/api/salon/staff/{self.bola.pk}/commissions/", {
            "default_percent": "35", "services": [{"service": str(self.braids.pk), "percent": "45"}],
        }, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(salon.commission_percent(self.bola, self.wash), Decimal("35"))
        self.assertEqual(salon.commission_percent(self.bola, self.braids), Decimal("45"))

    def test_a_rate_above_100_is_refused(self):
        res = self.api.put(f"/api/salon/staff/{self.bola.pk}/commissions/", {"default_percent": "150"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_recording_a_job_over_the_api(self):
        res = self.api.post("/api/salon/jobs/", {
            "customer_name": "Mrs Eze",
            "lines": [{"service": str(self.braids.pk), "staff": str(self.ada.pk)},
                      {"product": "Hair cream", "unit_price": "3500", "quantity": 1}],
            "payments": [{"method": "transfer", "amount": "18500", "reference": "NIP123"}],
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["total"], "18500.00")
        self.assertEqual(len(res.data["lines"]), 2)

    def test_a_till_mistake_comes_back_as_a_plain_message(self):
        res = self.api.post("/api/salon/jobs/", {
            "lines": [{"service": str(self.braids.pk), "staff": str(self.ada.pk)}],
            "payments": [{"method": "cash", "amount": "100"}],
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("add up to", res.data["detail"])

    def test_the_summary_endpoint(self):
        self.job()
        res = self.api.get("/api/salon/summary/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["total"], Decimal("15000.00"))

    def test_voiding_over_the_api(self):
        job = self.job()
        res = self.api.post(f"/api/salon/jobs/{job.pk}/void/", {"reason": "Customer left"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "void")

    def test_bank_details_need_ten_digits(self):
        res = self.api.patch("/api/salon/profile/", {"account_number": "123"}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.api.patch("/api/salon/profile/", {"account_number": "0123456789", "bank_name": "GTBank", "account_name": "Glow"}, format="json")
        self.assertEqual(res.status_code, 200)


class PrivacyTest(Base):
    def test_another_salon_cannot_see_this_salons_staff_or_takings(self):
        self.job()
        rival_owner, _ = make_salon("rival")
        api = APIClient()
        api.force_authenticate(rival_owner)
        self.assertEqual(api.get("/api/salon/staff/").data, [])
        self.assertEqual(api.get("/api/salon/summary/").data["total"], Decimal("0.00"))
        self.assertEqual(api.get(f"/api/salon/staff/{self.ada.pk}/commissions/").status_code, 404)
        self.assertEqual(api.patch(f"/api/salon/staff/{self.ada.pk}/", {"name": "Hacked"}, format="json").status_code, 404)

    def test_a_shopper_cannot_use_the_salon_api(self):
        shopper = User.objects.create_user(email="shopper@example.com", password="testpass12345")
        api = APIClient()
        api.force_authenticate(shopper)
        self.assertEqual(api.get("/api/salon/staff/").status_code, 403)

    def test_a_platform_admin_cannot_read_a_salons_takings_through_the_api(self):
        boss = User.objects.create_user(email="boss@example.com", password="testpass12345", role=UserRole.ADMIN, is_staff=True)
        self.job()
        api = APIClient()
        api.force_authenticate(boss)
        res = api.get("/api/salon/summary/")
        self.assertIn(res.status_code, (404,))

    def test_one_owner_with_two_shops_picks_with_business_id(self):
        second = Business.objects.create(
            owner=self.owner, name="Second", slug="second", legal_name="Second Ltd",
            registration_number="RC9999", status=BusinessStatus.APPROVED, category=BusinessCategory.SALON_SPA,
        )
        api = APIClient()
        api.force_authenticate(self.owner)
        self.assertEqual(len(api.get(f"/api/salon/staff/?business={second.pk}").data), 0)
        self.assertEqual(len(api.get("/api/salon/staff/").data), 2)

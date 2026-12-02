"""
Finding things in another city: a shopper in Asaba looking for a product that is
sold in Lagos, comparing shops by price and by review.
"""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.businesses.choices import BusinessStatus
from apps.businesses.models import Business, BusinessLocation, BusinessRating
from apps.products.models import Product
from apps.users.models import User, UserRole


def shop(slug, city, *, status=BusinessStatus.APPROVED):
    owner = User.objects.create_user(email=f"{slug}@example.com", password="testpass12345", role=UserRole.VENDOR)
    b = Business.objects.create(
        owner=owner, name=slug.title(), slug=slug, legal_name=slug + " Ltd",
        registration_number="RC" + slug[:6].upper(), status=status,
    )
    lat, lng = {"Asaba": ("6.2003", "6.7331"), "Lagos": ("6.5244", "3.3792")}[city]
    BusinessLocation.objects.create(
        business=b, address=f"1 {city} road", city=city, state="X", country="Nigeria",
        latitude=Decimal(lat), longitude=Decimal(lng),
    )
    return b


def rate(business, score, who):
    customer = User.objects.create_user(email=f"{who}@example.com", password="testpass12345")
    BusinessRating.objects.create(business=business, customer=customer, score=score)


class CitySearchTest(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.asaba = shop("ada", "Asaba")
        self.lagos1 = shop("bola", "Lagos")
        self.lagos2 = shop("chi", "Lagos")
        self.hidden = shop("hidden", "Lagos", status=BusinessStatus.PENDING)
        for b, price in ((self.asaba, "3000"), (self.lagos1, "2500"), (self.lagos2, "2000"), (self.hidden, "100")):
            Product.objects.create(business=b, name="Soulmate hair cream", price=Decimal(price), stock=5, is_active=True)
        rate(self.lagos1, 5, "r1")
        rate(self.lagos2, 2, "r2")
        rate(self.asaba, 4, "r3")

    def names(self, **params):
        res = self.api.get("/api/products/", {"search": "soulmate", **params})
        self.assertEqual(res.status_code, 200)
        rows = res.data["results"] if isinstance(res.data, dict) else res.data
        return [r["business_name"] for r in rows], rows

    def test_products_from_every_city_show_up_by_default(self):
        names, _ = self.names()
        self.assertCountEqual(names, ["Ada", "Bola", "Chi"])  # the pending shop never shows

    def test_a_product_carries_its_shops_city_and_rating(self):
        _, rows = self.names()
        bola = next(r for r in rows if r["business_name"] == "Bola")
        self.assertEqual(bola["business_city"], "Lagos")
        self.assertEqual(bola["shop_rating"], 5.0)
        self.assertEqual(bola["shop_rating_count"], 1)

    def test_filter_to_one_city(self):
        names, _ = self.names(city="lagos")
        self.assertCountEqual(names, ["Bola", "Chi"])

    def test_cheapest_first(self):
        names, _ = self.names(city="Lagos", ordering="price")
        self.assertEqual(names, ["Chi", "Bola"])

    def test_best_reviewed_first(self):
        names, _ = self.names(ordering="-shop_rating")
        self.assertEqual(names[0], "Bola")

    def test_only_shops_with_a_good_enough_review(self):
        names, _ = self.names(min_rating="4")
        self.assertCountEqual(names, ["Ada", "Bola"])  # Chi is 2 stars, filtered out

    def test_the_question_from_the_user_cheapest_in_lagos_with_a_good_review(self):
        names, _ = self.names(city="Lagos", min_rating="4", ordering="price")
        self.assertEqual(names, ["Bola"])

    def test_a_product_with_no_reviews_still_lists(self):
        shop("newbie", "Lagos")
        Product.objects.create(
            business=Business.objects.get(slug="newbie"), name="Soulmate hair cream",
            price=Decimal("1500"), stock=5, is_active=True,
        )
        names, rows = self.names(city="Lagos")
        self.assertIn("Newbie", names)
        self.assertIsNone(next(r for r in rows if r["business_name"] == "Newbie")["shop_rating"])

    def test_the_cities_list_counts_live_shops_only(self):
        res = self.api.get("/api/shops/cities/")
        self.assertEqual(res.status_code, 200)
        by_city = {r["city"]: r["shops"] for r in res.data}
        self.assertEqual(by_city, {"Lagos": 2, "Asaba": 1})  # the pending shop is not counted

    def test_shops_in_a_city_even_when_the_shopper_is_far_away(self):
        res = self.api.get("/api/shops/nearby/", {"lat": "6.2003", "lng": "6.7331", "city": "Lagos"})
        self.assertCountEqual([r["name"] for r in res.data], ["Bola", "Chi"])

    def test_nearby_without_a_city_still_uses_the_radius(self):
        res = self.api.get("/api/shops/nearby/", {"lat": "6.2003", "lng": "6.7331", "radius_km": 15})
        self.assertEqual([r["name"] for r in res.data], ["Ada"])

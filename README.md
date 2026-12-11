# SmartMall (Check-O)

> **Location-aware multi-vendor marketplace for Nigeria and Africa.**
> Find products in physical shops near you, compare prices, order online, track delivery.

---

## What Is SmartMall?

SmartMall is a platform where customers search for a product and instantly see which physical shops near them have it in stock — with real prices, shop ratings, and distance. They can order online and choose between home delivery or picking it up from the shop.

Think of it as **Google Maps meets Jumia**, built specifically for the Nigerian market and African commerce.

---

## The Problem It Solves

Right now in Nigeria, if someone in Asaba wants to buy a specific phone model, they:
1. Ask on WhatsApp groups
2. Physically walk to the market
3. Check shop by shop manually
4. Negotiate, buy, carry it home

SmartMall replaces that entire process:
1. Open the app
2. Search "Tecno Camon 30"
3. See 12 shops within 3km with prices and ratings
4. Order from the best option, get it delivered or pick it up

---

## Who It's For

**Customers:** Anyone who wants to find and buy products from local shops near them without leaving their house.

**Vendors:** Physical shop owners — market traders, boutiques, supermarkets, electronics shops — who want to reach more customers online without paying Jumia's commissions.

---

## What Makes It Unique

- **Nigeria-first** — Paystack and Flutterwave built natively, Naira prices, Nigerian market context
- **Location-aware** — shows shops near you sorted by distance, with a city switch to look at another town
- **Searches the whole country** — someone in Asaba can search Lagos shops, filter by city, sort by cheapest or best reviewed
- **Check-O holds the money** — shoppers pay Check-O, shops are paid after the customer has collected the goods
- **Physical shop discovery** — connects customers to real shops, not warehouses
- **AI-powered** — customers talk to an AI assistant that searches real shops and recommends products in plain language including Nigerian Pidgin
- **Vendor owned** — vendors control their shop, prices, and stock completely
- **Multi-channel stock** — large businesses (supermarkets, chains) can allocate separate stock for SmartMall without affecting their physical store inventory

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Django 5, Django REST Framework |
| Realtime | Django Channels, WebSocket, Redis |
| Database | PostgreSQL (Neon in production) |
| Auth | JWT (SimpleJWT) |
| Mobile app | React Native, Expo SDK 57 (expo-router, react-query, zustand), run in Expo Go |
| Payments | Paystack (live path), Flutterwave, Stripe |
| Files | Cloudinary (product photos) |
| Scheduler | cron-job.org calling a protected endpoint every 5 minutes |
| AI Assistant | Claude API (Anthropic) |
| ML | scikit-learn, pandas, numpy |
| API Docs | Swagger / ReDoc |
| Containerisation | Docker Compose |
| Deployment | Render (free web service) + Neon Postgres |

---

## Project Phases

| Phase | Description | Status |
|---|---|---|
| Phase 1 | Core marketplace — auth, vendors, products | ✅ Complete |
| Phase 2 | Commerce engine — cart, orders, payments | ✅ Complete |
| Phase 3 | Delivery, realtime, tracking, location, ratings, pickup | ✅ Complete |
| Phase 4 | Monetisation — subscriptions, ads, promotions | ✅ Complete |
| Phase 5 | AI + ML — customer assistant, smart search, demand forecast | ✅ Complete |
| Phase 6 | Mobile app — React Native (Expo) customer + vendor screens | 🔄 In progress (runs in Expo Go) |
| Phase 7 | Money — commission, vendor earnings, nightly payout batches, admin money pages | ✅ Built, being verified live |
| Phase 8 | Search across cities, AI chat screen, cross-town delivery | 🔄 City search done; AI chat and delivery zones next |
| Phase 9 | Services and salon tool — staff, commission, till, daily close, pay, expenses, reports, staff logins, bookings | 🔄 Salon tool built and being tested; bookings next |

---

## Key Features

### For Customers
- Search products by name — see all nearby shops with prices and ratings
- AI shopping assistant — find products in plain English or Pidgin
- Compare prices across multiple shops
- Cart, checkout, and secure payment (Paystack / Flutterwave / Stripe)
- Home delivery or pick up in store
- Real-time order tracking via WebSocket
- Pickup code system — collect order at shop with a unique code
- Personalised product recommendations
- City switch on Home and Search — "Near me" or any city that has shops; filter "★ 4 and above"; sort by best match, cheapest, or best reviewed

### For Vendors
- Register shop with physical location
- List products with stock, prices, and photos
- Receive and manage orders from one dashboard
- Vendor AI assistant — ask about sales, stock, demand forecasts
- Channel allocation — reserve separate stock for SmartMall vs physical store
- Subscription plans (Free, Starter, Growth, Pro)
- Featured listings and discount promotions
- Delivery management (vendor riders or logistics partners)
- Real-time notifications on every order event
- **Earnings tab** — what is ready to be paid, what is waiting for the customer to collect, what has been paid, and the list of successful payments
- **Bank details screen** — account number (10 digits), bank and account name that payouts go to

### For the Platform
- Multi-vendor marketplace — thousands of shops in one place
- Vendor verification workflow — businesses reviewed before going live
- Subscription monetisation — vendors pay for premium features
- Promotions engine — vendors pay to feature their products
- Analytics — track impressions, clicks, conversions
- Background tasks — auto-expire pickup orders, auto-renew subscriptions
- **Money admin pages** — commission settings, per-shop overrides, order earnings, payout batches, ledger adjustments, vendor overview
- **Owner alerts** — Check-O staff are notified when a shopper pays and when an order is collected

---

## Architecture

SmartMall follows a strict **service-layer architecture**:

```
Views → Services → Models
```

- Views only handle requests and responses
- All business logic lives in service layer
- Models are pure data — no workflow logic

### Project Structure

```
smartmall/
├── backend/
│   ├── apps/
│   │   ├── users/          — auth, JWT, roles
│   │   ├── businesses/     — vendor registration, location, ratings
│   │   ├── products/       — catalog, channel allocation
│   │   ├── cart/           — cart and checkout
│   │   ├── orders/         — order lifecycle, pickup flow
│   │   ├── payments/       — Paystack, Flutterwave, Stripe + webhooks
│   │   ├── delivery/       — shipments, tracking, providers
│   │   ├── notifications/  — realtime + DB notifications
│   │   ├── subscriptions/  — vendor subscription plans
│   │   ├── ads/            — promotions, featured listings
│   │   ├── analytics/      — event tracking
│   │   ├── finance/        — commission, order earnings, nightly payout batches, ledger, vendor earnings API
│   │   ├── salon/          — salon till: staff, services, per-staff commission, daily takings (isolated from orders/finance)
│   │   └── ai_assistant/   — AI chat, smart search, demand forecast
│   ├── tasks.py            — scheduled task entry points (frequent / hourly / daily)
│   ├── core/
│   │   ├── task_runner.py  — the protected endpoint the scheduler calls
│   │   ├── base_models.py
│   │   ├── constants/
│   │   ├── exceptions/
│   │   ├── middleware/
│   │   ├── permissions/
│   │   ├── utils/
│   │   └── validators/
│   ├── realtime/
│   │   ├── consumers/      — WebSocket consumers
│   │   ├── events/         — event type constants
│   │   └── websocket_utils.py
│   └── config/
│       ├── settings/
│       │   ├── base.py
│       │   ├── dev.py
│       │   └── prod.py
│       ├── urls.py
│       ├── asgi.py
│       └── wsgi.py
├── ai/
│   ├── assistant/          — customer + vendor AI assistants
│   └── tools/              — database query tools for AI
├── ml/
│   ├── demand/             — demand prediction model
│   └── ranking/            — smart search ranking
├── mobile/                 — Expo / React Native app (src/app screens, src/services, src/store, src/components)
└── docs/
```

---

## API Endpoints (Summary)

| Category | Endpoints |
|---|---|
| Auth | Register, login, token refresh, logout, password reset |
| Businesses | CRUD, verify, location, nearby search, ratings |
| Products | CRUD, channel allocation, nationwide search with `?city=`, `?min_rating=`, `ordering=price` / `-shop_rating` |
| Cart | Add, update, remove, checkout |
| Orders | List, detail, status transitions, pickup flow |
| Payments | Initiate, webhooks (Paystack, Flutterwave, Stripe) |
| Delivery | Shipments, tracking, provider management |
| Shops | Nearby (`/api/shops/nearby/`, optional `?city=`), list of cities with shops (`/api/shops/cities/`) |
| Vendor money | `GET /api/vendor/earnings/`, `GET/PUT /api/vendor/bank-details/` |
| Salon (owner only) | `/api/salon/profile/`, `staff/`, `staff/<id>/commissions/`, `staff/<id>/login/`, `services/`, `jobs/`, `jobs/<id>/void/`, `summary/`, `close/`, `expenses/`, `pay/`, `report/`, `activity/` |
| Salon (staff member) | `/api/salon/my/` — their own work and balance only |
| Subscriptions | Plans, subscribe, cancel, renew |
| Ads | Promotions, featured products, discounts |
| AI | Customer chat, vendor chat, smart search, demand forecast |
| Notifications | List, mark read |
| Analytics | Event tracking |
| Internal | `/api/internal/run-tasks/` — the scheduler's door, needs the `X-Task-Token` header |

Full interactive documentation at: `/api/docs/` (Swagger UI)

---

## AI + ML Features

### Customer AI Shopping Assistant
Conversational AI powered by Claude (Anthropic). Customers chat naturally:

> *"I wan buy phone under 50k near me"*
> → AI searches real database, finds nearby shops, returns accurate prices and ratings

Understands Nigerian English and Pidgin. Never makes up products — only returns real data.

### Vendor AI Business Assistant
Helps vendors manage their shop through conversation:
- Sales summary and revenue breakdown
- Low stock alerts
- Pending order management
- Demand forecasts with restock recommendations

### Smart Search (ML-Ranked)
Multi-signal search ranking combining:
- Text relevance
- Distance from customer
- Shop rating
- Stock availability
- Promotion boost weight

### Demand Forecast
Analyses 90 days of order history. Accounts for Nigerian seasonal patterns — Sallah, Christmas, back-to-school, rainy season. Predicts days until stockout per product.

---

## Channel Allocation (Multi-Channel Stock)

Designed for supermarkets and large businesses that sell across multiple channels:

```
Ebeano Supermarket — Total stock: 100 bags of rice
    Physical store allocation: 80 bags
    SmartMall allocation:      20 bags  ← set in SmartMall dashboard

When a SmartMall customer orders 5 bags:
    SmartMall allocation: 15 bags  ← reduced
    Physical store stock: 80 bags  ← untouched
```

Physical store sales never affect SmartMall availability. No overselling. No conflict between channels.

---

## Money: How Check-O Handles Payments

Check-O is the middleman. The shopper pays Check-O (through Paystack); the shop is paid after the customer has the goods.

```
Shopper pays ──▶ Check-O holds the money ──▶ Customer collects / receives the order
                                                   │
                                                   ▼
                             Order earning becomes "payable"
                                                   │
                                  00:00 Lagos, every night
                                                   ▼
                       One payout batch (Settlement) per shop per day
                                                   │
                          Admin pays the shop and clicks "Mark as paid"
```

### Order earning states

| State | Meaning |
|---|---|
| waiting | Shopper has paid; the order is not yet collected or delivered |
| payable | Collected or delivered; will go into tonight's batch |
| settled | Included in a batch that has been paid |
| void | Order cancelled or expired; nothing is owed |

### Commission

- Charged on the **goods total only** — never on the delivery fee, which goes to the shop in full.
- Defaults (editable in Admin → Money settings): **5%**, minimum **₦100** per order, **30 days** commission-free from the day a shop is verified.
- The minimum is never more than the goods total, and is not applied when a shop's percentage is 0.
- Each shop can have its own percentage, free-until date or monthly fee (Admin → Shop money settings).
- Vendor amount = goods − commission + delivery fee.
- The defaults are created automatically the first time they are needed; opening Money settings only lets you change them.

### Adjustments

Negative items (a refund after the shop was already paid, a monthly fee) are recorded as ledger adjustments and taken off the shop's next payout. If an adjustment is bigger than the payout, the balance carries forward.

### Safety rules

- Bookkeeping never blocks an order: if the ledger fails, the order still goes through, the error is logged, and the nightly run repairs any missing earning.
- Each shop gets at most one batch per Lagos day.
- Payouts are made manually from the admin (bank transfer), using "Export for my bank" to get the list.
- Payment provider fees (Paystack) are paid by Check-O out of its commission; the rates in settings are estimates to be confirmed against the Paystack dashboard.

### Admin → "Money: commission and payouts"

| Page | What it shows |
|---|---|
| Money settings | Default commission, minimum, free days, owner alert email |
| Shop money settings | Per-shop override, free period, monthly fee, bank details |
| Order earnings | Every order's commission and vendor amount, with its state |
| Settlements | Payout batches; actions "Mark as paid" and "Export for my bank" |
| Ledger adjustments | Refunds and fees taken off future payouts |
| Vendor overview | One row per shop: payments received, waiting, payable, paid |

### Vendor view

The vendor app's **Earnings** tab shows the amount ready to be paid, the amount still waiting for customers to collect, what has been paid, the next payout time, a warning if bank details are missing, and the list of successful payments.

---

## Searching Across Cities

The product search covers every approved shop in the country, not only the ones nearby.

- Each result shows the shop's **city** and **rating**.
- Choose a city with the city chip on Home or Search. "Near me" is the default; the choice is remembered while the app is open.
- Filters: `?city=Lagos`, `?min_rating=4`. Sorting: `ordering=price` (cheapest first) or `ordering=-shop_rating` (best reviewed first).
- Example: "cheapest hair cream in Lagos from a shop rated 4★ or above" is a single query.
- Delivery between towns is not yet enforced; today a shop in another city is best used for buying for someone there, or collecting in person. See "What's Next".

---

## Salon Tool (Services)

For salons, barbers and other service businesses. It is a business tool for the shop owner, kept separate from the marketplace's orders and money.

**Built (phase 1):**
- Staff list; each staff member gets their own commission: a usual rate plus an optional rate for any service. A specific service rate wins over the usual rate.
- Services with a price and duration.
- The till ("New sale"): one or more services (with who did each), optional products, discounts by editing the price, and a split payment across cash, transfer and card. Payments must add up exactly to the total.
- Commission is worked out on the **service price only** (products earn none unless the owner sets a product rate) and **stored on each job**, so changing a rate never rewrites old sales.
- Sales are never deleted. They can be voided with a reason and then stop counting.
- Daily summary: takings by payment method and by staff, commission owed to staff, what the salon keeps.
- Till settings: cash on or off, and the salon's account shown to customers who pay by transfer.
- Privacy: only the salon's owner can read its staff, rates and takings through the API; the platform admin pages are read-only.
- The mobile app shows a **Salon** tab for shops in the "Beauty & Salon" category.

**Also built (phases 2 and 3):**
- Close the day: expected cash (cash sales, minus cash expenses, minus cash paid to staff) against the cash counted. A difference needs a written reason. Transfers and card totals are listed to check against bank and POS statements.
- Staff pay: what each person has earned (voided sales excluded), been paid and is still owed. Payments cannot exceed what is owed.
- Expenses (rent, stock, supplies, power, transport, other), voided with a reason, never deleted.
- Profit report for today, the last 7 days, this month or last month: takings, staff commission, expenses, profit, takings by payment method, by staff, best-selling services, and spending by category.
- Activity trail: every void, payment, rate change, price change, setting change and close is recorded with who did it; it cannot be edited.
- Staff logins (role `salon_staff`): the owner gives a staff member an email and password. They see only their own work, commission and balance, and cannot call any owner screen. A removed staff member can no longer sign in.

**Planned:**
- Phase 4: services shown in the marketplace, booking with time slots, walk-in blocking, reminders, deposits and cancellation rules.

### How Check-O earns from salons

| Money | Check-O's share |
|---|---|
| Marketplace booking paid through Check-O | The normal marketplace commission (5%, with the minimum and the free period) |
| Till payment made through Check-O ("Pay with Check-O": a Paystack QR or link at the till, held and paid out at midnight) | **3%** (planned) |
| Cash at the till | None |
| The salon tool itself | A monthly fee, **waived when about 70% or more of the salon's takings go through Check-O** (planned) |

Paystack's fee is roughly 1.5% plus ₦100 (confirm the current rate), so a rate below about 2.5% would leave nothing after it. Direct transfers to the salon's own account are allowed for now but earn Check-O nothing; "Pay with Check-O" is meant to replace them.

---

### Shop till and stock (built)

The salon tool is now a **shop till for any business**. Every seller gets a Till tab (Salon for a Beauty & Hair or Salon & Spa shop).

- **Selling products.** The owner searches the shop's own products and rings them up. A sale takes the items off the same stock the online shop sells from, so a till sale and an online order can never sell the same unit twice. Selling more than is in stock is refused. Voiding a sale puts the items back once.
- **Stock screen.** Goods that came in, a stock count (a difference needs a reason), the warning level, the cost price and the selling price. Changing the price is written to the activity trail. Sales already made keep the price they were sold at.
- **Low-stock alerts.** When a sale takes an item down to its warning level the owner gets a message in the app inbox straight away, and the till home shows a banner. Phone push notifications are not built yet.
- **Profit.** The report now takes off the cost of the goods sold as well as commission and expenses.

### Front desk (receptionist) and the Windows version (built)

- The owner creates a receptionist login (Till tab, then Front desk). She can ring up sales at the listed prices, choose which staff member did the work, take split payments, and read the sales she rang up today.
- She cannot see commission, takings or reports, change a price, edit or void anything, or reach any owner screen. Every owner endpoint is closed to her role, and tests check each one. Only the owner can add staff, set commission, and edit or cancel records.
- The same app runs in a browser on Windows (Expo web build). The receptionist signs in with the same login on a PC or on her phone. The web build is hosted as a free Render static site and talks to the same server. It needs the site's address added to `CORS_ALLOWED_ORIGINS` on the API.

### Categories

The old "Beauty & Salon" category is now two: **Beauty & Hair** and **Salon & Spa**. Both get the salon tools. The Beauty tile on the home screen shows shops from both.

## Payment Gateways

| Provider | Use Case | Webhook |
|---|---|---|
| Paystack | Nigerian cards, bank transfer, USSD | ✅ Implemented |
| Flutterwave | West Africa, mobile money | ✅ Implemented |
| Stripe | International cards | ✅ Implemented |

All webhooks verify cryptographic signatures before processing — no fake payment confirmations possible.

---

## WebSocket Events

Real-time notifications delivered via WebSocket:

| Event | Triggered When |
|---|---|
| `order.placed` | Customer places order |
| `payment.confirmed` | Payment webhook received |
| `order.status_changed` | Order moves to new status |
| `shipment.updated` | Shipment status changes |
| `order.pickup_reminder` | 24hr / 6hr / 1hr before pickup deadline |
| `order.pickup_expired` | 48hr pickup window expires |
| `subscription.activated` | Vendor subscription goes live |

---

## Quick Start

```bash
# Clone and configure
git clone https://github.com/your-username/smartmall.git
cd smartmall
cp .env.example .env   # fill in your values

# Run with Docker
docker compose up --build

# Run migrations
docker compose exec backend python manage.py migrate

# Create admin account
docker compose exec backend python manage.py createsuperuser

# Access
API:     http://localhost:8000/api/
Swagger: http://localhost:8000/api/docs/
Admin:   http://localhost:8000/admin/
```

---

## Environment Variables

```env
SECRET_KEY=your-secret-key
DATABASE_URL=postgres://user:pass@localhost:5432/smartmall
REDIS_URL=redis://localhost:6379/0
FRONTEND_ORIGIN=http://localhost:3000

# Payment Gateways
PAYSTACK_SECRET_KEY=sk_test_xxx
FLUTTERWAVE_SECRET_KEY=FLWSECK_TEST-xxx
FLUTTERWAVE_WEBHOOK_SECRET=your-webhook-secret
STRIPE_SECRET_KEY=sk_test_xxx
STRIPE_WEBHOOK_SECRET=whsec_xxx

# Production hosting
CLOUDINARY_URL=cloudinary://key:secret@cloud_name
TASK_RUNNER_TOKEN=long-random-string   # the scheduler sends this as X-Task-Token

# AI Assistant
ANTHROPIC_API_KEY=sk-ant-xxx
```

---

## Running Tests

```bash
cd backend
python manage.py test
```

The money module has its own tests (`apps/finance/tests/test_finance.py`) and city search has `apps/businesses/tests/test_city_search.py`. Note: SQLite ignores row locks, so also run the suite against Postgres before relying on payment code.

Test coverage includes all 5 phases — auth, businesses, products, cart, orders, payments, delivery, location, ratings, pickup flow, subscriptions, promotions, AI assistant, smart search, demand forecast, and channel allocation.

---

## Deployment (Render + Neon)

The backend runs on a free Render web service with a Neon Postgres database.

```bash
# Push to GitHub — Render auto-deploys the new commit
git push origin main
```

- Live API / admin: `https://checko-api.onrender.com/` (admin at `/admin/`).
- The free instance sleeps after inactivity and can take about 50 seconds (or return 503) on the first request.
- New migrations (such as `finance.0001_initial`) must be applied to the live database; check the deploy logs for "Applying …".
- Product photos live on Cloudinary, because the free host wipes its disk on every deploy.

---

## Background Tasks

### In production (cron-job.org)

A cron-job.org job calls `/api/internal/run-tasks/` **every 5 minutes** with the header `X-Task-Token: <TASK_RUNNER_TOKEN>`. Each call runs:

| Tier | When | Examples |
|---|---|---|
| frequent | every call | cancel unpaid orders, release held stock, settle pending payments |
| hourly | first 5 minutes of each hour | pickup reminders, pickup expiry, promotion cleanup |
| daily | first 5 minutes after 00:00 Lagos | subscription renewal, **nightly payout batches**, cleanup |

Notes: a `200` means the call was accepted, not that every sweep settled something. The job can fail with 503 while the free instance wakes up, and cron-job.org disables a job after repeated failures — check it occasionally.

### Locally

Run scheduled tasks via management command:

```bash
# Run all hourly tasks (pickup expiry, reminders, promotion cleanup)
python manage.py run_tasks --hourly

# Run all daily tasks (subscription renewal, cleanup)
python manage.py run_tasks --daily
```

---

## 🚀 Go-To-Market — Asaba, Delta State

### The Vision
SmartMall starts in Asaba — the commercial capital of Delta State, sitting on the
Asaba/Onitsha axis, one of the busiest trade corridors in Nigeria.

### Target Markets in Asaba

| Market | Products | Priority |
|---|---|---|
| Ogbeogonogo Market | Everything | 🔴 First |
| Cable Point Market | Phones, electronics | 🔴 First |
| Nnebisi Road | Fashion, boutiques | 🟡 Second |
| Asaba Main Market | General goods | 🟡 Second |

**Next city after Asaba:** Onitsha (20 minutes away)

### Zero Budget Launch Plan

| Week | Goal |
|---|---|
| Week 1 | Deploy free (Render + Neon), create social media pages |
| Week 2 | First 5 vendors (personal contacts) |
| Week 3 | First 20 test customers (WhatsApp groups) |
| Week 4 | Fix issues, validate, prepare for live payments |

### The Vendor Pitch

> *"SmartMall helps customers in Asaba find your shop online. When someone searches
> for what you sell, your shop appears with your price. They can order and pick up
> or get it delivered. I want to list your shop for free — it takes 20 minutes."*

### Funding Opportunities

| Programme | Amount | When |
|---|---|---|
| Tony Elumelu Foundation | $5,000 USD | Apply every January |
| NIRSAL MFB (CBN) | ₦500,000–₦3M | Rolling |
| YouWIN Connect | Up to ₦10M | Check youwin.gov.ng |
| Google for Startups Africa | Cloud credits + mentorship | Rolling |
| Delta State Innovation Hub | Mentorship + support | Asaba — contact directly |

### Legal Steps (In Order, As Funds Allow)

| Step | When | Cost |
|---|---|---|
| Paystack individual account | Before first transaction | Free |
| Domain name | First revenue | ₦5,000 |
| CAC registration | First paying customer | ₦50,000–100,000 |
| TIN (FIRS) | After CAC | Free |
| Corporate bank account | After CAC | Free |
| Vendor agreement (lawyer) | Before 20 vendors | ₦50,000–150,000 |
| NDPC data protection | Before 100 users | Varies |
| Trademark | At ₦500,000 revenue | ₦25,000–50,000 |

### Realistic Timeline

| Month | Goal |
|---|---|
| 1 | 5 vendors, 20 test users, backend live |
| 2 | 15 vendors, first real transactions |
| 3 | 30 vendors, ₦50,000–100,000 GMV |
| 4 | Apply Tony Elumelu Foundation |
| 5 | Register CAC, go fully professional |
| 6 | Expand to Onitsha |
| 12 | Go national |

---

## What's Next

1. ✅ Backend — complete, deployed on Render + Neon
2. ✅ Payments with Paystack (test mode) and the 5-minute scheduler
3. ✅ Money module — commission, ledger, nightly batches, admin pages (verifying live)
4. 🔄 Mobile app in Expo Go — customer and vendor flows work; Earnings, bank details and city search to be tested on a phone
5. ⬜ AI chat screen ("which shop in Asaba has Soulmate hair cream, cheapest, good reviews?") using the existing `ai/` and `ml/` tools, aware of city
6. ⬜ Cross-town delivery rules (per-shop delivery zones, "this shop doesn't deliver to your area")
7. ⬜ **Delivery drivers and riders** — drivers register with their details (name, phone, ID, vehicle, guarantor, town); each one is verified before going live. A driver switches "Available" on or off. When a shop has goods to deliver it sees the available drivers nearby, with their rating and fee, and sends a request; the driver accepts or declines, collects the goods, and the shopper tracks the delivery. Builds on the existing delivery and shipment code and on the delivery zones above. Needs: driver verification, a fee rule, proof of delivery (the pickup code), ratings, and a rule for lost or damaged goods.
8. ⬜ **Buying for someone in Nigeria from abroad** — a person in the USA, UK or elsewhere searches Nigerian shops and pays by international card; the order is collected or delivered to the recipient in Nigeria (recipient name, phone and pickup code shared by message). Needs: confirm international cards with Paystack, a "sending to someone" checkout option, and a clear rule that delivery or pickup is inside Nigeria.
9. ⬜ **Salon bookings** (see "Salon Tool"), then **Pay with Check-O at the till** (Paystack QR/link, 3% on till payments, monthly fee waived at about 70% digital)
10. ⬜ **Restaurants** — search for a dish in a town; a dish the kitchen has run out of is switched off in the app at once ("Finished" switch), so it disappears from search. Needs opening hours, preparation time and food delivery (after delivery zones).
11. ⬜ **Hotel bookings** — hotels with vacant rooms and their prices per night, booked by date range with a deposit and a cancellation rule. Built on the same booking engine as salon bookings, with a way for the hotel to block rooms it sold by phone or walk-in.
12. ⬜ Payout detail screen, per-payout statement (CSV) and a "Query this payout" button for vendors
13. ⬜ Smaller items: browse without an account, prefill delivery address, push notifications, minimum order amount
14. ⬜ Build the APK, switch Paystack to live keys, rotate any exposed test key
15. ⬜ Launch with real vendors in Asaba, then Onitsha and beyond

**Other countries later:** the design allows it in stages (see "Growing beyond Nigeria" below). Nigeria comes first.

Before holding real customer money at scale, get advice from a lawyer or accountant (Paystack split payments are an alternative to holding funds yourself).

---

## Growing Beyond Nigeria

| Already in the design | Needs work before a new country |
|---|---|
| Shops and branches store a country; city search is not Nigeria-specific | Currency on orders, earnings, commission minimum and payouts (today the money module assumes naira) |
| Products carry a currency field; gateway services take a currency | One payment gateway per country (Paystack covers some African markets; Stripe or Flutterwave elsewhere) |
| Gateways are separate classes behind one base interface | Payout details beyond a 10-digit Nigerian account; local tax and licensing rules |
| Commission, ledger and batches are per shop | Delivery zones and address formats per country |

Suggested order: Nigeria, then people abroad buying for family in Nigeria, then another African market a gateway already supports, and only then markets such as the USA, where holding customers' money is regulated (Stripe Connect is the usual route).

---

## Important Links

| Resource | URL |
|---|---|
| CAC Registration | cac.gov.ng |
| FIRS (TIN) | firs.gov.ng |
| NDPC (Data Protection) | ndpc.gov.ng |
| Paystack | paystack.com/ng |
| Flutterwave | flutterwave.com |
| Anthropic (AI) | console.anthropic.com |
| Tony Elumelu Foundation | tonyelumelufoundation.org |
| Google for Startups Africa | startup.google.com/intl/africa |

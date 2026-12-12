# Mkulima App

**Mkulima App** is a full-stack Django application that connects farmers and buyers in a streamlined marketplace. It provides product listings, real-time chat, secure payments, and subscription management â€” all designed to help farmers reach a wider audience and buyers find the best deals.

## Table of Contents

- [Features](#features)  
- [Tech Stack](#tech-stack)  
- [Architecture Overview](#architecture-overview)  
- [Installation](#installation)  
- [Usage](#usage)  
- [Project Structure](#project-structure)  
- [Environment Variables](#environment-variables)  
- [Running Tests](#running-tests)  
- [Contributing](#contributing)  
- [License](#license)

---

## Features

1. **User Authentication & Roles**  
   - Custom user model with roles: Farmer, Buyer, and Admin.  
   - Secure registration, login, and logout flows.

2. **Product Listings**  
   - Farmers publish wholesale offers with price, unit, minimum order, grade, and terms.
   - Buyers browse and filter active offers; stock is reserved when an order is placed.
   - Buyers rate delivered orders; ratings appear on offers and supplier profiles.
   - Supplier profiles and the farmer dashboard show fulfilment rate, average delivery time, and repeat buyers.
   - Farmers compare their prices with active peer offers in their region on the market prices page.
   - Paid orders move through packed, shipped, and delivered fulfilment stages.
   - Buyers can reorder a previous purchase at the current offer price and stock level.
   - Buyers save favourite suppliers and saved marketplace filters with alerts for new matching offers.
   - Buyers get an order-status digest grouping purchases into payment, dispatch, transit, delivered, and review stages with overdue flags.
   - The farmer dashboard includes a fulfilment queue with one-click stage updates.

3. **Order Notifications**
   - Buyers and suppliers receive direct order updates in the notifications inbox.
   - Admins publish announcements with text, images, or video, targeted by audience and region.
   - An unread badge in the navigation highlights new order activity.
   - Negotiation messages, offers, and closures also notify the other party with a direct link back to the room.
   - Unread negotiation messages show a badge in the navigation and on each inbox conversation.

4. **Secure Negotiation & Messaging**
   - Buyer and supplier negotiate price and quantity inside a participant-bound room.  
   - Structured offers can be accepted to create an order automatically.  
   - Staff can review negotiations and leave internal oversight notes.

5. **Payments & Subscriptions**
   - Payment gateway integration (suspended by default; configurable when ready).  
   - Tiered subscription plans (e.g., Basic, Premium) with expiry dates.

6. **Admin Dashboard**
   - Manage users, products, and transactions.
   - Review analytics, top offers/suppliers/buyers, and export orders as CSV.

---

## Tech Stack

- **Language:** Python 3.9+  
- **Framework:** Django 3.2+ (including Django Channels for real-time features)  
- **Database:** PostgreSQL (recommended), or any other supported RDBMS  
- **Payment Integration:** Gateway adapter (suspended by default)  
- **Front-End:** Django Templates, HTML5, CSS (Tailwind or Bootstrap recommended), JavaScript  
- **Real-Time:** Redis (as the Channels layer backend)  
- **Deployment:** Daphne (ASGI) with WhiteNoise, Render blueprint included

---

## Architecture Overview

```mermaid
flowchart LR
    A[Client Browser] --> B[Django Templates]
    B --> C[(Django Backend)]
    C -->|HTTP| D[Products, Accounts, Payments, etc.]
    C -->|WebSockets| E[Channels + Redis]
    D --> F[(PostgreSQL DB)]
    C -->|API| G[Payment Gateway (suspended)]
```

1. **Client** interacts via Django templates and WebSockets for real-time chat.  
2. **Django** processes requests using multiple apps (accounts, products, chat, subscriptions, payments).  
3. **Redis** handles WebSocket messages through **Channels**.  
4. **PostgreSQL** (or another RDBMS) stores persistent data (users, products, transactions).  
5. **AzamPay** processes secure payments.

---

## Installation

1. **Clone the Repository:**
   ```bash
   git clone https://github.com/mkulima-connect/MkulimaConnect.git
   cd MkulimaConnect
   ```

2. **Create a Virtual Environment (Recommended):**
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/Mac
   venv\Scripts\activate     # Windows
   ```

3. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure Environment:**
   - Copy `.env.example` to `.env` and adjust values as needed.
   - SQLite is used by default. To use PostgreSQL/MySQL, set `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.

5. **Apply Migrations:**
   ```bash
   python manage.py migrate
   ```

6. **Create a Superuser (Admin Account):**
   ```bash
   python manage.py createsuperuser
   ```

7. **Run the Server:**
   ```bash
   python manage.py runserver
   ```
   Access the site at [http://127.0.0.1:8000](http://127.0.0.1:8000).

---

## Usage

1. **Landing Page:**  
   Visit `/` to see the landing page with features and call-to-action buttons.

2. **Sign Up / Login:**  
   - `/accounts/signup/` for new users (choose role: farmer, buyer, or admin).  
   - `/accounts/login/` to log in.

3. **Posting a Product (Farmer):**  
   - Navigate to `/products/create/` (requires farmer role).  
   - Provide title, description, price, location, and an image.

4. **Browsing Products (Buyer):**  
   - Go to `/products/` to see all posted products.  
   - Click on any product to view details and start a chat with the farmer.

5. **Negotiation:**  
   - Open an offer and choose **Negotiate with supplier** to start a room.  
   - Track all negotiations at `/chat/`; staff oversight is at `/chat/oversight/`.  
   - Messages are also saved when WebSockets are unavailable (HTTP fallback).

6. **Subscription & Payments:**  
   - Subscribe at `/subscriptions/subscribe/`.  
   - Process payments at `/payments/initiate/<order_id>/` (gateway suspended by default until configured).

7. **Admin Panel:**  
   - `/admin/` to manage users, products, and transactions.

---

## Project Structure

`
MkulimaConnect/
â”œâ”€â”€ MkulimaSystem/        # Django project (settings, urls, asgi/wsgi)
â”œâ”€â”€ accounts/             # Custom user, auth, profile
â”œâ”€â”€ products/             # Product listings, reviews
â”œâ”€â”€ orders/               # Order placement/detail
â”œâ”€â”€ payments/             # Transactions/payment gateway integration
â”œâ”€â”€ chat/                 # Channels consumers/routing
â”œâ”€â”€ subscriptions/        # Subscription plans
â”œâ”€â”€ templates/            # Django templates
â”œâ”€â”€ static/               # Static assets
â”œâ”€â”€ manage.py
â”œâ”€â”€ requirements.txt
â”œâ”€â”€ .env.example
â””â”€â”€ README.md
`

> Note: This repository was reconstructed from a flattened upload. Some modules are baseline scaffolding and should be validated against intended business logic before production use.
---

## Environment Variables

Set variables in `.env` (see `.env.example`):

```bash
SECRET_KEY=django-insecure-change-me
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost

# Optional DB override (SQLite default)
# DATABASE_URL=postgres://user:pass@host:5432/dbname?sslmode=require
# DB_ENGINE=django.db.backends.postgresql
# DB_NAME=
# DB_USER=
# DB_PASSWORD=
# DB_HOST=
# DB_PORT=
# DB_SSL_REQUIRE=True

# HTTPS (applied when DEBUG=False)
# SECURE_SSL_REDIRECT=True
# SECURE_HSTS_SECONDS=31536000

# Channels/Redis (blank = in-memory, single process)
REDIS_URL=

# Optional S3-compatible media storage
# AWS_STORAGE_BUCKET_NAME=
# AWS_ACCESS_KEY_ID=
# AWS_SECRET_ACCESS_KEY=
# AWS_S3_REGION_NAME=
# AWS_S3_ENDPOINT_URL=
# AWS_S3_CUSTOM_DOMAIN=

# Payments (gateway suspended by default)
PAYMENT_GATEWAY_ENABLED=False
PYTHON_GATEWAY_URL=
PAYMENT_API_TOKEN=
```

Settings are loaded in `MkulimaSystem/settings.py` via environment variables (with `django-environ` when installed).

### Production security defaults

When `DEBUG=False` the app refuses to start with the example `SECRET_KEY` or
without `DATABASE_URL`/`DB_ENGINE`, so a misconfigured deploy cannot silently
serve with an insecure key or an ephemeral SQLite database. It also enforces
HTTPS redirects, secure cookies, HSTS, `X-Frame-Options: DENY`, and
`X-Content-Type-Options: nosniff`.

Postgres connections require TLS by default in production (`DB_SSL_REQUIRE`).
Render's internal connection strings do not require TLS, so the app adds
`sslmode=require`; set `DB_SSL_REQUIRE=False` only for a database that cannot
serve TLS.

Keep `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` limited to the exact public
hostnames (the Render blueprint lists the Render subdomain and the optional
custom domain). Renaming the Render service and custom-domain DNS records are
documented in [DEPLOY.md](DEPLOY.md). After changing dependencies, run:

```bash
pip install pip-audit
pip-audit -r requirements.txt
```

### Promoting the production superuser

An idempotent post-migration hook creates or promotes a staff/superuser from
environment variables on every deploy:

| Variable | Purpose |
| --- | --- |
| `SUPERUSER_USERNAME` | Username to create or promote (required to enable the hook). |
| `SUPERUSER_EMAIL` | Email address for the account. |
| `SUPERUSER_PASSWORD` | Initial password for a new account or one without a usable password. |

Because it runs from `migrate` (already part of the Render build command) it
works without dashboard shell access, including on free instances. Set the three
variables on the Render service's *Environment* page and redeploy. Existing
passwords are never overwritten, and the hook refuses to promote a username that
already belongs to a different email address. The same logic is available as
`python manage.py ensure_superuser`.

---

## Running Tests

Run unit tests and integration tests with:

```bash
python manage.py test
```

- **accounts/tests.py**: Tests for custom user creation and authentication.  
- **products/tests.py**: Tests for product listing, creation, and detail views.  
- **payments/tests.py**: Tests for AzamPay integration and transaction logic.  
- **subscriptions/tests.py**: Tests for subscription creation and expiration.  
- **tests/test_chat.py**: Tests for participant access, offers, order creation, and oversight.

---

## Contributing

1. **Fork** the repository and **clone** your fork.  
2. Create a **feature branch** (`git checkout -b feature/new-feature`).  
3. **Commit** your changes (`git commit -m 'Add new feature'`).  
4. **Push** to your fork (`git push origin feature/new-feature`).  
5. Open a **Pull Request** to the main branch of this repository.

Please make sure your code adheres to the projectâ€™s coding standards and includes relevant tests.

---

## License

This project is licensed under the [MIT License](LICENSE). Feel free to use, modify, and distribute this software. See the [LICENSE](LICENSE) file for details.

---

**Thank you for using the Mkulima App!** If you have any questions or feedback, please open an issue or reach out to the maintainers. Happy coding!
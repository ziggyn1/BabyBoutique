# Alintelle — boutique de botez
First functional MVP for internal testing. The original visual demo remains on main. This version supports a live catalog, embroidered personalization, variant stock, order placement (cash on delivery, simulated in demo mode), a protected admin dashboard at /admin.html, image uploads, shipping cost, and order states.

## Internal deployment (Hermes)
Use separate Docker Compose project (e.g. `alintelle-test`), database and media volumes. Copy .env.example to .env and replace both database password occurrences with the same random URL-safe secret. Set a unique admin password; it is hashed at first startup, never placed into source code. Choose an unused local port. Run `docker compose -p alintelle-test up -d --build`; check /health. Route only the shop through Traefik with valid HTTPS and restricted test access; no public database ports. Configure exact origin and BIND9 test DNS as needed. Back up pgdata and shopdata together. Keep all other services untouched.
- Default ALINTELLE_DEMO=1: four synthetic products and example prices, mock customer orders only. Do not enter real customer information.
- Real launch: separate empty database/volumes, ALINTELLE_DEMO=0 and ALINTELLE_ACCEPT_ORDERS=0 initially. Configure approved real catalog images, prices, shipping, merchant identity, legal/privacy/returns/terms, security review, backups and recovery, payment/fulfilment, retention, test HTTPS and Postgres. Enable orders only after explicit approval and production validation. No real card payments or automatic emails implemented.
- Admin: open /admin.html. Product code must be a unique lowercase slug. Mark unavailable products inactive. Stock blank means made to order. Cancelling orders before shipping restores reserved stock for retained variants. Existing orders snapshot their purchase amounts and selected personalizations. Statistics count completed order totals, not accounted receipts.
- The admin password environment is only bootstrap, not a password reset; use a controlled reset procedure if needed. Secure cookies require HTTPS. Do not disable HTTPS outside isolated local testing.
- Actual generated image sheet is demo material, not actual merchandise.
## Local smoke test
```sh
python -m pip install -r requirements.txt httpx
python -m unittest discover -s tests -v
ALINTELLE_DEMO=1 ALINTELLE_COOKIE_SECURE=0 ALINTELLE_ADMIN_PASSWORD='unique-test-password' uvicorn shop:app --host 127.0.0.1 --port 8000
```
SQLite local smoke tests cover authorization, CSRF, checkout price and stock, invalid choices, cancellation, and session logout. PostgreSQL container runtime and browser user journeys require integration validation when Hermes deploys.

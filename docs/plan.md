# MVP implementation plan
1. Define product/order validation, persistent storage, admin sessions and seed data. Tests: unauthorized admin, exact authoritative amounts, invalid variant, XSS-safe render, atomic stock, invalid CSRF, order cancellation.
2. Connect storefront and admin. Test app endpoints and JS syntax; use original CSS and imagery. Demonstrative prices and checkout do not represent real orders.
3. Containerize production configuration and write Hermes deployment instructions. Test local SQLite mode; Postgres runtime must be validated on dedicated test environment prior to production.

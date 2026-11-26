# GODDESS Storefront (local demo)

Flask + SQLite fashion storefront with the existing 9-category catalogue, product galleries, customer accounts, cart, wishlist, coupon checkout, order history and admin dashboard. This update adds customer profile/address management, a separate admin sign-in, one-time first-admin setup, and clearly labelled simulated online payments.

## Run on Windows
1. Extract the ZIP.
2. Open the inner `GODDESS_STORE` folder in VS Code (the folder containing `app.py`).
3. Double-click `run.bat`, or run `cmd /c run.bat` from that folder's VS Code terminal.
4. Open http://127.0.0.1:5000

## First administrator setup
1. While the app is running on this computer, open http://127.0.0.1:5000/admin/setup
2. Enter the administrator name, email, and a unique password (minimum 10 characters).
3. After the account is created, the one-time setup page closes and redirects to the admin login.
4. Sign in at http://127.0.0.1:5000/admin/login

The first-admin setup page is restricted to local requests and becomes unavailable after the first admin account is created. Customer registration cannot create administrator accounts. Admin passwords are stored as password hashes.

## Customer features added
- Login page includes a separate **Login as Admin** link.
- Homepage shows **SIGN IN** while logged out and **MY ACCOUNT** after customer login.
- `/account` allows customers to update their name and primary contact number, add/edit/delete multiple saved delivery addresses, set a default address, and store a separate phone number for every address.
- Checkout supports selecting a saved address or entering a new address and choosing Cash on Delivery, Google Pay, Paytm, or PhonePe.
- Online payment choices are simulations only. The customer must explicitly select the demo-success confirmation. No real UPI payment is initiated or collected.

## Demo coupons
- `WELCOME10` — 10% off, minimum ₹1,000
- `GODDESS15` — 15% off, minimum ₹2,500
- `FIRST500` — ₹500 off, minimum ₹3,000

The included catalogue contains 50 products across nine categories. Each product starts with 5 units of stock. `_01` is selected as the main product image when available.

Database file `goddess.db` is created automatically on first run. Existing product, customer, order and wishlist records are retained during schema upgrades. The old hardcoded sample admin account is removed so the owner can create a private administrator account through the one-time setup page.

## Important before public deployment
This is a local demonstration application. Before accepting real orders, set a strong random `GODDESS_SECRET` environment variable, deploy behind HTTPS, add CSRF protection and rate limiting, configure backups/privacy/legal pages, and integrate a verified payment gateway. The demo payment simulation is not a real payment processor.

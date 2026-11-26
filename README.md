# GODDESS — Fashion E-Commerce Web Application

A full-stack fashion e-commerce web application built using **Python, Flask, SQLite, HTML, CSS, and JavaScript**.

GODDESS provides a fashion storefront with product browsing, customer accounts, shopping cart, wishlist, coupon-based checkout, order management, and a separate administrator dashboard.

**GitHub Repository:** https://github.com/Ramkumar-208/GODDESS-Ecommerce

---

## 1. Key Features

### Customer Features
- Customer registration, login, and authentication.
- Browse products across 9 categories.
- Product galleries and product details.
- Shopping cart and wishlist management.
- Coupon-based discounts.
- Customer profile management.
- Multiple saved delivery addresses.
- Separate phone number for each delivery address.
- Order placement and order history.
- Selection of saved delivery addresses during checkout.

### Checkout and Payments
- Cash on Delivery (COD).
- Google Pay, Paytm, and PhonePe demo payment options.
- Explicit confirmation for simulated online payment success.
- Payment method recorded with the order.

**Payment Disclaimer:** Online payments are simulations only. No real UPI transaction or payment collection takes place.

### Administrator Features
- Separate administrator login.
- One-time first-administrator registration.
- Admin dashboard.
- Product, order, and store management capabilities.

---

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | SQLite |
| Frontend | HTML, CSS, JavaScript |
| Product Catalogue | JSON |
| Development Environment | Visual Studio Code |
| Version Control | Git and GitHub |

---

## 3. Project Structure

```text
GODDESS_STORE/
│
├── app.py
├── products.json
├── requirements.txt
├── run.bat
├── README.md
├── .gitignore
│
├── static/
│   ├── css/
│   ├── js/
│   └── images/
│
└── templates/
    ├── admin_setup.html
    ├── auth.html
    ├── base.html
    ├── cart.html
    ├── checkout.html
    ├── home.html
    ├── product.html
    ├── shop.html
    └── ...
```

The SQLite database (`goddess.db`) is generated automatically when the application runs for the first time.

---

## 4. Installation and Setup

### Requirements
- Windows operating system
- Python installed
- Git (optional, for cloning the repository)

### Option A — Run from the project folder

1. Download or clone the repository.
2. Open the inner `GODDESS_STORE` folder in Visual Studio Code.
3. Run `run.bat` by double-clicking it, or execute:

```powershell
cmd /c run.bat
```

4. Open the application in your browser:

http://127.0.0.1:5000

### Option B — Clone using Git

```bash
git clone https://github.com/Ramkumar-208/GODDESS-Ecommerce.git
cd GODDESS-Ecommerce
```

Open the project folder containing `app.py` in Visual Studio Code and run:

```powershell
cmd /c run.bat
```

---

## 5. First Administrator Setup

The application uses a one-time administrator registration process.

1. Start the application.
2. Open:

http://127.0.0.1:5000/admin/setup

3. Enter the administrator name, email address, and a unique password.
4. The password must contain at least 10 characters.
5. After registration, the setup page becomes unavailable.
6. Access the administrator login page:

http://127.0.0.1:5000/admin/login

The first-admin setup page is restricted to local requests. Customer registration cannot create administrator accounts. Administrator passwords are stored as password hashes.

---

## 6. Demo Coupons

| Coupon Code | Discount | Minimum Order |
|---|---:|---:|
| WELCOME10 | 10% | ₹1,000 |
| GODDESS15 | 15% | ₹2,500 |
| FIRST500 | ₹500 | ₹3,000 |

---

## 7. Product Catalogue

- 50 products included.
- 9 product categories.
- Each product starts with 5 units of stock.
- `_01` is selected as the main product image when available.

---

## 8. Database

The application uses SQLite for persistent data storage.

- Database file: `goddess.db`
- Automatically created on the first run.
- Existing product, customer, order, and wishlist records are retained during schema upgrades.

The database is excluded from the Git repository to prevent customer and application data from being published.

---

## 9. Security and Deployment Limitations

This application is intended as a local demonstration project.

Before production deployment, the following improvements are required:

- Configure a strong, randomly generated `GODDESS_SECRET` environment variable.
- Deploy using HTTPS.
- Implement CSRF protection.
- Add rate limiting and additional authentication safeguards.
- Configure database backups.
- Add appropriate privacy policy and legal pages.
- Integrate a verified payment gateway for real transactions.

**Important:** The included online payment options are demonstration simulations and are not connected to a real payment processor.

---

## 10. Project Status

The application has been run and manually tested by the developer in a local environment.

This repository contains the application source code and the setup instructions required to run the project locally.
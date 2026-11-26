from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from pathlib import Path
import sqlite3, json, os, uuid, re

BASE = Path(__file__).resolve().parent
DB = BASE / "goddess.db"
UPLOAD = BASE / "static" / "uploads"
UPLOAD.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get("GODDESS_SECRET", "goddess-local-demo-change-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

CATEGORIES = ["Dresses", "Skirts", "Ethnic Wear", "Blouses", "Tops", "Co-ord Sets", "Footwear", "Bags", "Accessories"]
CAT_CODES = {"Dresses":"DR", "Skirts":"SK", "Ethnic Wear":"EW", "Blouses":"BL", "Tops":"TP", "Co-ord Sets":"CS", "Footwear":"FW", "Bags":"BG", "Accessories":"AC"}
COVER_FILES = {"Dresses":"DR_COVER.jpg", "Skirts":"SK_COVER.jpg", "Ethnic Wear":"EW_COVER.jpg", "Blouses":"BL_COVER.webp", "Tops":"TP_COVER.jpg", "Co-ord Sets":"CS_COVER.PNG", "Footwear":"FW_COVER.jpg", "Bags":"BG_COVER.jpg", "Accessories":"AC_COVER.jpg"}
STATUSES = ["Placed", "Confirmed", "Processing", "Shipped", "Out for delivery", "Delivered", "Cancelled"]
PAYMENT_METHODS = {"COD":"Cash on Delivery", "GPay":"Google Pay (Demo)", "Paytm":"Paytm (Demo)", "PhonePe":"PhonePe (Demo)"}


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def add_column_if_missing(con, table, column, definition):
    names = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
    if column not in names:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, is_admin INTEGER DEFAULT 0, phone TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY, sku TEXT UNIQUE, name TEXT NOT NULL, category TEXT NOT NULL,
        description TEXT, price REAL NOT NULL, colour TEXT, sizes TEXT, stock INTEGER DEFAULT 5,
        image TEXT, images TEXT, active INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS coupons(
        id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, amount REAL NOT NULL,
        min_order REAL DEFAULT 0, active INTEGER DEFAULT 1, expires TEXT
    );
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, total REAL NOT NULL, discount REAL DEFAULT 0,
        coupon TEXT, status TEXT DEFAULT 'Placed', customer_name TEXT, phone TEXT, address TEXT,
        payment_method TEXT DEFAULT 'Cash on Delivery', payment_status TEXT DEFAULT 'Pending',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS order_items(
        id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, product_name TEXT, sku TEXT,
        size TEXT, qty INTEGER, price REAL, image TEXT, FOREIGN KEY(order_id) REFERENCES orders(id)
    );
    CREATE TABLE IF NOT EXISTS wishlist(
        user_id INTEGER, product_id INTEGER, PRIMARY KEY(user_id,product_id),
        FOREIGN KEY(user_id) REFERENCES users(id), FOREIGN KEY(product_id) REFERENCES products(id)
    );
    CREATE TABLE IF NOT EXISTS user_addresses(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, label TEXT DEFAULT 'Home', full_name TEXT NOT NULL,
        phone TEXT NOT NULL, line1 TEXT NOT NULL, line2 TEXT DEFAULT '', city TEXT NOT NULL,
        state TEXT NOT NULL, postal_code TEXT NOT NULL, landmark TEXT DEFAULT '', is_default INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    add_column_if_missing(con, "users", "phone", "TEXT DEFAULT ''")
    add_column_if_missing(con, "orders", "payment_method", "TEXT DEFAULT 'Cash on Delivery'")
    add_column_if_missing(con, "orders", "payment_status", "TEXT DEFAULT 'Pending'")
    # Remove the insecure sample administrator from earlier builds so the owner can use one-time setup.
    con.execute("DELETE FROM users WHERE is_admin=1 AND lower(email)='admin@goddess.com'")
    if con.execute("SELECT COUNT(*) n FROM products").fetchone()["n"] == 0:
        data = json.loads((BASE / "products.json").read_text(encoding="utf-8"))
        for p in data:
            con.execute("""INSERT INTO products(sku,name,category,description,price,colour,sizes,stock,image,images)
                VALUES(?,?,?,?,?,?,?,?,?,?)""", (p["sku"], p["name"], p["category"], p["description"], p["price"], p["colour"], json.dumps(p["sizes"]), 5, p["primary"], json.dumps(p["images"])))
    if con.execute("SELECT COUNT(*) n FROM coupons").fetchone()["n"] == 0:
        con.executemany("INSERT INTO coupons(code,kind,amount,min_order) VALUES(?,?,?,?)", [("WELCOME10", "percent", 10, 1000), ("GODDESS15", "percent", 15, 2500), ("FIRST500", "fixed", 500, 3000)])
    con.commit()
    con.close()


def current_user():
    if not session.get("uid"):
        return None
    con = db()
    user = con.execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()
    con.close()
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or not user["is_admin"]:
            flash("Administrator sign-in required.", "error")
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper


def product_row(row):
    product = dict(row)
    product["sizes"] = json.loads(product["sizes"] or '["XS","S","M","L","XL"]')
    product["images"] = json.loads(product["images"] or "[]")
    return product


def cart_data():
    raw = session.get("cart", {})
    if not raw:
        return [], 0
    con = db()
    items, total = [], 0
    for key, value in raw.items():
        try:
            pid, qty, size = int(key), int(value.get("qty", 1)), value.get("size", "M")
        except (TypeError, ValueError):
            continue
        row = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
        if row:
            product = product_row(row)
            line = product["price"] * qty
            total += line
            items.append({"product": product, "qty": qty, "size": size, "line": line})
    con.close()
    return items, total


def wishlist_count(user):
    if not user:
        return 0
    con = db()
    count = con.execute("SELECT COUNT(*) n FROM wishlist WHERE user_id=?", (user["id"],)).fetchone()["n"]
    con.close()
    return count


@app.context_processor
def inject():
    user = current_user()
    return {"user": user, "categories": CATEGORIES,
            "cart_count": sum(int(v.get("qty", 1)) for v in session.get("cart", {}).values()),
            "wishlist_count": wishlist_count(user)}


def customer_id():
    return current_user()["id"]


def admin_exists():
    con = db()
    exists = con.execute("SELECT 1 FROM users WHERE is_admin=1 LIMIT 1").fetchone() is not None
    con.close()
    return exists


def is_local_request():
    return request.remote_addr in ("127.0.0.1", "::1", "localhost")


@app.route("/")
def home():
    con = db()
    featured = [product_row(r) for r in con.execute("SELECT * FROM products WHERE active=1 ORDER BY id LIMIT 8")]
    counts = {r["category"]: r["n"] for r in con.execute("SELECT category,COUNT(*) n FROM products WHERE active=1 GROUP BY category")}
    con.close()
    return render_template("home.html", featured=featured, counts=counts, covers=COVER_FILES)


@app.route("/shop")
def shop():
    category, query, sort = request.args.get("category", ""), request.args.get("q", ""), request.args.get("sort", "featured")
    sql, args = "SELECT * FROM products WHERE active=1", []
    if category in CATEGORIES:
        sql += " AND category=?"
        args.append(category)
    if query:
        sql += " AND (name LIKE ? OR sku LIKE ? OR description LIKE ?)"
        args += [f"%{query}%"] * 3
    sql += {"price_low": " ORDER BY price ASC", "price_high": " ORDER BY price DESC", "name": " ORDER BY name ASC"}.get(sort, " ORDER BY id")
    con = db()
    products = [product_row(r) for r in con.execute(sql, args)]
    con.close()
    return render_template("shop.html", products=products, selected=category, q=query, sort=sort)


@app.route("/product/<int:pid>")
def product_detail(pid):
    con = db()
    row = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
    if not row:
        con.close()
        return render_template("404.html"), 404
    product = product_row(row)
    related = [product_row(r) for r in con.execute("SELECT * FROM products WHERE category=? AND id!=? AND active=1 LIMIT 4", (product["category"], pid))]
    con.close()
    return render_template("product.html", p=product, related=related)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email) or len(password) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.", "error")
        else:
            con = db()
            try:
                con.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)", (name, email, generate_password_hash(password)))
                con.commit()
                uid = con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()["id"]
                session.clear()
                session["uid"] = uid
                flash("Your account is ready.", "success")
                return redirect(url_for("home"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "error")
            finally:
                con.close()
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        con = db()
        user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        con.close()
        if user and not user["is_admin"] and check_password_hash(user["password"], password):
            session.clear()
            session["uid"] = user["id"]
            flash("Welcome back.", "success")
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") and not nxt.startswith("//") else url_for("home"))
        flash("Customer email or password is incorrect.", "error")
    return render_template("auth.html", mode="login")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        con = db()
        user = con.execute("SELECT * FROM users WHERE email=? AND is_admin=1", (email,)).fetchone()
        con.close()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["uid"] = user["id"]
            flash("Administrator access granted.", "success")
            return redirect(url_for("admin"))
        flash("Administrator email or password is incorrect.", "error")
    return render_template("auth.html", mode="admin_login")


@app.route("/admin/setup", methods=["GET", "POST"])
def admin_setup():
    if not is_local_request():
        return render_template("404.html"), 404
    if admin_exists():
        flash("Initial administrator setup has already been completed.", "error")
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        name = request.form.get("name", "").strip() or "GODDESS Administrator"
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
            flash("Enter a valid email address.", "error")
        elif len(password) < 10:
            flash("Use a password with at least 10 characters.", "error")
        elif password != confirm:
            flash("The passwords do not match.", "error")
        else:
            con = db()
            try:
                # Re-check inside the write transaction to prevent two first-admin registrations.
                con.execute("BEGIN IMMEDIATE")
                if con.execute("SELECT 1 FROM users WHERE is_admin=1 LIMIT 1").fetchone():
                    raise ValueError("Administrator setup has already been completed.")
                con.execute("INSERT INTO users(name,email,password,is_admin) VALUES(?,?,?,1)", (name, email, generate_password_hash(password)))
                con.commit()
                flash("Administrator account created. Sign in with your new credentials.", "success")
                return redirect(url_for("admin_login"))
            except (sqlite3.IntegrityError, ValueError) as exc:
                con.rollback()
                flash(str(exc) if isinstance(exc, ValueError) else "That email address is already registered.", "error")
            finally:
                con.close()
    return render_template("admin_setup.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("home"))


@app.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if current_user()["is_admin"]:
        return redirect(url_for("admin"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not name:
            flash("Name is required.", "error")
        else:
            con = db()
            con.execute("UPDATE users SET name=?,phone=? WHERE id=?", (name, phone, customer_id()))
            con.commit()
            con.close()
            flash("Your personal information has been saved.", "success")
            return redirect(url_for("account"))
    con = db()
    addresses = con.execute("SELECT * FROM user_addresses WHERE user_id=? ORDER BY is_default DESC,id DESC", (customer_id(),)).fetchall()
    user = con.execute("SELECT * FROM users WHERE id=?", (customer_id(),)).fetchone()
    con.close()
    return render_template("account.html", addresses=addresses, account_user=user)


def address_values(form):
    return {
        "label": form.get("label", "Home").strip() or "Home",
        "full_name": form.get("full_name", "").strip(),
        "phone": form.get("phone", "").strip(),
        "line1": form.get("line1", "").strip(),
        "line2": form.get("line2", "").strip(),
        "city": form.get("city", "").strip(),
        "state": form.get("state", "").strip(),
        "postal_code": form.get("postal_code", "").strip(),
        "landmark": form.get("landmark", "").strip(),
    }


def save_address(values, uid, address_id=None):
    required = ["full_name", "phone", "line1", "city", "state", "postal_code"]
    if any(not values[k] for k in required):
        raise ValueError("Complete the name, phone number, address, city, state and PIN code.")
    con = db()
    try:
        if address_id:
            existing = con.execute("SELECT id FROM user_addresses WHERE id=? AND user_id=?", (address_id, uid)).fetchone()
            if not existing:
                raise ValueError("Saved address not found.")
            con.execute("UPDATE user_addresses SET label=?,full_name=?,phone=?,line1=?,line2=?,city=?,state=?,postal_code=?,landmark=? WHERE id=? AND user_id=?",
                        (values["label"], values["full_name"], values["phone"], values["line1"], values["line2"], values["city"], values["state"], values["postal_code"], values["landmark"], address_id, uid))
        else:
            is_first = not con.execute("SELECT 1 FROM user_addresses WHERE user_id=? LIMIT 1", (uid,)).fetchone()
            con.execute("INSERT INTO user_addresses(user_id,label,full_name,phone,line1,line2,city,state,postal_code,landmark,is_default) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (uid, values["label"], values["full_name"], values["phone"], values["line1"], values["line2"], values["city"], values["state"], values["postal_code"], values["landmark"], 1 if is_first else 0))
        con.commit()
    finally:
        con.close()


@app.post("/account/address/add")
@login_required
def account_address_add():
    try:
        save_address(address_values(request.form), customer_id())
        flash("Delivery address saved.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("account"))


@app.post("/account/address/<int:address_id>/edit")
@login_required
def account_address_edit(address_id):
    try:
        save_address(address_values(request.form), customer_id(), address_id)
        flash("Saved address updated.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("account"))


@app.post("/account/address/<int:address_id>/delete")
@login_required
def account_address_delete(address_id):
    con = db()
    row = con.execute("SELECT is_default FROM user_addresses WHERE id=? AND user_id=?", (address_id, customer_id())).fetchone()
    con.execute("DELETE FROM user_addresses WHERE id=? AND user_id=?", (address_id, customer_id()))
    if row and row["is_default"]:
        next_address = con.execute("SELECT id FROM user_addresses WHERE user_id=? ORDER BY id LIMIT 1", (customer_id(),)).fetchone()
        if next_address:
            con.execute("UPDATE user_addresses SET is_default=1 WHERE id=?", (next_address["id"],))
    con.commit()
    con.close()
    flash("Address removed.", "success")
    return redirect(url_for("account"))


@app.post("/account/address/<int:address_id>/default")
@login_required
def account_address_default(address_id):
    con = db()
    if con.execute("SELECT 1 FROM user_addresses WHERE id=? AND user_id=?", (address_id, customer_id())).fetchone():
        con.execute("UPDATE user_addresses SET is_default=0 WHERE user_id=?", (customer_id(),))
        con.execute("UPDATE user_addresses SET is_default=1 WHERE id=? AND user_id=?", (address_id, customer_id()))
        con.commit()
        flash("Default delivery address updated.", "success")
    con.close()
    return redirect(url_for("account"))


@app.route("/wishlist")
@login_required
def wishlist():
    con = db()
    rows = con.execute("SELECT p.* FROM products p JOIN wishlist w ON p.id=w.product_id WHERE w.user_id=? AND p.active=1", (customer_id(),)).fetchall()
    con.close()
    return render_template("wishlist.html", products=[product_row(r) for r in rows])


@app.post("/wishlist/toggle/<int:pid>")
@login_required
def wishlist_toggle(pid):
    con = db()
    found = con.execute("SELECT 1 FROM wishlist WHERE user_id=? AND product_id=?", (customer_id(), pid)).fetchone()
    if found:
        con.execute("DELETE FROM wishlist WHERE user_id=? AND product_id=?", (customer_id(), pid))
        message = "Removed from wishlist."
    else:
        con.execute("INSERT OR IGNORE INTO wishlist(user_id,product_id) VALUES(?,?)", (customer_id(), pid))
        message = "Added to wishlist."
    con.commit()
    con.close()
    flash(message, "success")
    return redirect(request.referrer or url_for("shop"))


@app.post("/cart/add/<int:pid>")
def cart_add(pid):
    con = db()
    row = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
    con.close()
    if not row:
        flash("Product not found.", "error")
        return redirect(url_for("shop"))
    try:
        qty = max(1, min(10, int(request.form.get("qty", 1))))
    except ValueError:
        qty = 1
    size = request.form.get("size", "M")
    product = product_row(row)
    if size not in product["sizes"]:
        size = product["sizes"][0]
    cart = session.get("cart", {})
    key = str(pid)
    existing = cart.get(key, {})
    new_qty = int(existing.get("qty", 0)) + qty
    if new_qty > product["stock"]:
        flash(f"Only {product['stock']} currently available.", "error")
    else:
        cart[key] = {"qty": new_qty, "size": size}
        session["cart"] = cart
        flash("Added to bag.", "success")
    return redirect(request.referrer or url_for("cart"))


@app.route("/cart")
def cart():
    items, total = cart_data()
    return render_template("cart.html", items=items, total=total)


@app.post("/cart/update")
def cart_update():
    cart_items = session.get("cart", {})
    pid = request.form.get("pid")
    try:
        qty = int(request.form.get("qty", 1))
    except ValueError:
        qty = 1
    if pid in cart_items:
        if qty <= 0:
            cart_items.pop(pid)
        else:
            con = db()
            row = con.execute("SELECT stock FROM products WHERE id=?", (int(pid),)).fetchone()
            con.close()
            cart_items[pid]["qty"] = min(qty, row["stock"] if row else qty)
    session["cart"] = cart_items
    return redirect(url_for("cart"))


def checkout_totals():
    items, total = cart_data()
    coupon_code = session.get("coupon")
    discount = 0
    if coupon_code:
        con = db()
        coupon = con.execute("SELECT * FROM coupons WHERE code=? AND active=1", (coupon_code,)).fetchone()
        con.close()
        if coupon and total >= coupon["min_order"]:
            discount = min(total, total * coupon["amount"] / 100 if coupon["kind"] == "percent" else coupon["amount"])
        else:
            session.pop("coupon", None)
            coupon_code = None
    return items, total, discount, coupon_code


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total, discount, coupon_code = checkout_totals()
    if not items:
        flash("Your bag is empty.", "error")
        return redirect(url_for("shop"))
    con = db()
    addresses = con.execute("SELECT * FROM user_addresses WHERE user_id=? ORDER BY is_default DESC,id DESC", (customer_id(),)).fetchall()
    customer = con.execute("SELECT * FROM users WHERE id=?", (customer_id(),)).fetchone()
    con.close()
    selected_address = None
    if request.method == "POST":
        address_id = request.form.get("address_id", "")
        if address_id:
            con = db()
            selected_address = con.execute("SELECT * FROM user_addresses WHERE id=? AND user_id=?", (address_id, customer_id())).fetchone()
            con.close()
            if not selected_address:
                flash("Please select one of your saved addresses.", "error")
                return redirect(url_for("checkout"))
            name, phone = selected_address["full_name"], selected_address["phone"]
            address = ", ".join(x for x in [selected_address["line1"], selected_address["line2"], selected_address["landmark"], selected_address["city"], selected_address["state"], selected_address["postal_code"]] if x)
        else:
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            address_line = request.form.get("address", "").strip()
            city = request.form.get("city", "").strip()
            state = request.form.get("state", "").strip()
            postal_code = request.form.get("postal_code", "").strip()
            address = ", ".join(x for x in [address_line, city, state, postal_code] if x)
            if not all([name, phone, address_line, city, state, postal_code]):
                flash("Complete the full delivery address, including city, state and PIN code.", "error")
                return redirect(url_for("checkout"))
            if request.form.get("save_address") == "yes":
                new_address = {"label": request.form.get("label", "Home"), "full_name": name, "phone": phone,
                               "line1": address_line, "line2": "", "city": city,
                               "state": state, "postal_code": postal_code, "landmark": ""}
                try:
                    save_address(new_address, customer_id())
                except ValueError as exc:
                    flash(str(exc), "error")
                    return redirect(url_for("checkout"))
        payment_method = request.form.get("payment_method", "COD")
        demo_success = request.form.get("demo_payment_success") == "yes"
        if not all([name, phone, address]):
            flash("Complete all delivery details.", "error")
        elif payment_method not in PAYMENT_METHODS:
            flash("Select a valid payment method.", "error")
        elif payment_method != "COD" and not demo_success:
            flash("Complete the clearly labelled demo payment step before placing your order.", "error")
        else:
            con = db()
            try:
                con.execute("BEGIN IMMEDIATE")
                for item in items:
                    latest = con.execute("SELECT stock FROM products WHERE id=?", (item["product"]["id"],)).fetchone()
                    if not latest or latest["stock"] < item["qty"]:
                        raise ValueError(f"Insufficient stock for {item['product']['name']}")
                payment_label = PAYMENT_METHODS[payment_method]
                payment_status = "COD - Pay on delivery" if payment_method == "COD" else "Paid (Demo Simulation)"
                cur = con.execute("INSERT INTO orders(user_id,total,discount,coupon,customer_name,phone,address,payment_method,payment_status) VALUES(?,?,?,?,?,?,?,?,?)",
                                  (customer_id(), total - discount, discount, coupon_code, name, phone, address, payment_label, payment_status))
                order_id = cur.lastrowid
                for item in items:
                    product = item["product"]
                    con.execute("INSERT INTO order_items(order_id,product_id,product_name,sku,size,qty,price,image) VALUES(?,?,?,?,?,?,?,?)",
                                (order_id, product["id"], product["name"], product["sku"], item["size"], item["qty"], product["price"], product["image"]))
                    con.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["qty"], product["id"]))
                con.commit()
                session["cart"] = {}
                session.pop("coupon", None)
                flash(f"Order #{order_id} placed successfully.", "success")
                return redirect(url_for("orders"))
            except Exception as exc:
                con.rollback()
                flash(str(exc), "error")
            finally:
                con.close()
    return render_template("checkout.html", items=items, total=total, discount=discount, coupon=coupon_code,
                           grand=total-discount, addresses=addresses, customer=customer)


@app.post("/coupon/apply")
def coupon_apply():
    code = request.form.get("code", "").strip().upper()
    items, total = cart_data()
    con = db()
    coupon = con.execute("SELECT * FROM coupons WHERE code=? AND active=1", (code,)).fetchone()
    con.close()
    if coupon and total >= coupon["min_order"]:
        session["coupon"] = code
        flash(f"Coupon {code} applied.", "success")
    else:
        flash("Coupon is invalid, inactive or the minimum order value is not met.", "error")
    return redirect(request.referrer or url_for("cart"))


@app.route("/orders")
@login_required
def orders():
    con = db()
    rows = con.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (customer_id(),)).fetchall()
    details = {o["id"]: con.execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],)).fetchall() for o in rows}
    con.close()
    return render_template("orders.html", orders=rows, details=details)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact")
def contact():
    return render_template("contact.html")


@app.route("/admin")
@admin_required
def admin():
    con = db()
    stats = {"customers": con.execute("SELECT COUNT(*) n FROM users WHERE is_admin=0").fetchone()["n"],
             "products": con.execute("SELECT COUNT(*) n FROM products").fetchone()["n"],
             "orders": con.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"],
             "revenue": con.execute("SELECT COALESCE(SUM(total),0) n FROM orders WHERE status!='Cancelled'").fetchone()["n"]}
    products = [product_row(r) for r in con.execute("SELECT * FROM products ORDER BY category,name")]
    order_rows = con.execute("SELECT o.*,u.email FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC LIMIT 100").fetchall()
    coupons = con.execute("SELECT * FROM coupons ORDER BY id DESC").fetchall()
    con.close()
    return render_template("admin.html", stats=stats, products=products, orders=order_rows, coupons=coupons, statuses=STATUSES)


@app.route("/admin/products/new", methods=["GET", "POST"])
@admin_required
def admin_new_product():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        sku = request.form.get("sku", "").strip().upper() or "GD" + uuid.uuid4().hex[:6].upper()
        try:
            price, stock = float(request.form.get("price", 0)), max(0, int(request.form.get("stock", 5)))
        except ValueError:
            price, stock = 0, 5
        if not name or category not in CATEGORIES or price <= 0:
            flash("Enter a product name, valid category and price.", "error")
        else:
            files = [f for f in request.files.getlist("images") if f and f.filename]
            urls = []
            for index, file in enumerate(files):
                ext = Path(secure_filename(file.filename)).suffix.lower()
                if ext in [".jpg", ".jpeg", ".png", ".webp"]:
                    filename = f"{sku}_{index+1:02d}{ext}"
                    file.save(UPLOAD / filename)
                    urls.append("/static/uploads/" + filename)
            con = db()
            try:
                con.execute("INSERT INTO products(sku,name,category,description,price,colour,sizes,stock,image,images) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (sku, name, category, request.form.get("description", ""), price, request.form.get("colour", "As shown"),
                             json.dumps([s.strip() for s in request.form.get("sizes", "XS,S,M,L,XL").split(",") if s.strip()]), stock,
                             urls[0] if urls else "", json.dumps(urls)))
                con.commit()
                flash("Product added to the catalogue.", "success")
                return redirect(url_for("admin") + "#products")
            except sqlite3.IntegrityError:
                flash("SKU already exists. Use a unique SKU.", "error")
            finally:
                con.close()
    return render_template("admin_product.html", categories=CATEGORIES)


@app.post("/admin/stock/<int:pid>")
@admin_required
def admin_stock(pid):
    try:
        delta = int(request.form.get("delta", 0))
    except ValueError:
        delta = 0
    con = db()
    row = con.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()
    if row:
        con.execute("UPDATE products SET stock=? WHERE id=?", (max(0, row["stock"] + delta), pid))
        con.commit()
        flash("Stock updated.", "success")
    con.close()
    return redirect(url_for("admin") + "#products")


@app.post("/admin/product/<int:pid>/toggle")
@admin_required
def admin_product_toggle(pid):
    con = db()
    con.execute("UPDATE products SET active=1-active WHERE id=?", (pid,))
    con.commit()
    con.close()
    flash("Product visibility updated.", "success")
    return redirect(url_for("admin") + "#products")


@app.post("/admin/coupons")
@admin_required
def admin_coupon_add():
    code, kind = request.form.get("code", "").strip().upper(), request.form.get("kind", "percent")
    try:
        amount, minimum = float(request.form.get("amount", 0)), float(request.form.get("min_order", 0))
    except ValueError:
        amount, minimum = 0, 0
    con = db()
    try:
        if kind not in ("percent", "fixed") or amount <= 0 or minimum < 0:
            raise ValueError
        con.execute("INSERT INTO coupons(code,kind,amount,min_order) VALUES(?,?,?,?)", (code, kind, amount, minimum))
        con.commit()
        flash("Coupon created.", "success")
    except (sqlite3.IntegrityError, ValueError):
        flash("Coupon could not be created. Check the code and discount values.", "error")
    con.close()
    return redirect(url_for("admin") + "#coupons")


@app.post("/admin/coupon/<int:cid>/toggle")
@admin_required
def admin_coupon_toggle(cid):
    con = db()
    con.execute("UPDATE coupons SET active=1-active WHERE id=?", (cid,))
    con.commit()
    con.close()
    return redirect(url_for("admin") + "#coupons")


@app.post("/admin/order/<int:oid>/status")
@admin_required
def admin_order_status(oid):
    status = request.form.get("status")
    if status in STATUSES:
        con = db()
        old = con.execute("SELECT status FROM orders WHERE id=?", (oid,)).fetchone()
        if old and old["status"] != "Cancelled" and status == "Cancelled":
            for item in con.execute("SELECT product_id,qty FROM order_items WHERE order_id=?", (oid,)).fetchall():
                con.execute("UPDATE products SET stock=stock+? WHERE id=?", (item["qty"], item["product_id"]))
        elif old and old["status"] == "Cancelled" and status != "Cancelled":
            for item in con.execute("SELECT product_id,qty FROM order_items WHERE order_id=?", (oid,)).fetchall():
                row = con.execute("SELECT stock FROM products WHERE id=?", (item["product_id"],)).fetchone()
                if row and row["stock"] >= item["qty"]:
                    con.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["qty"], item["product_id"]))
        con.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
        con.commit()
        con.close()
        flash("Order status updated.", "success")
    return redirect(url_for("admin") + "#orders")


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

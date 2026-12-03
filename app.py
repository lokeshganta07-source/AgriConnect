
import os
import sqlite3
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort, g
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "agriconnect-development-key-change-before-deployment")
app.config["DATABASE"] = os.path.join(app.instance_path, "agriconnect.db")

os.makedirs(app.instance_path, exist_ok=True)


# ---------------- DATABASE ----------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(app.config["DATABASE"])
    db.execute("PRAGMA foreign_keys = ON")

    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('farmer','buyer')),
        phone TEXT DEFAULT '',
        location TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS crops (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        farmer_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT DEFAULT '',
        quantity REAL NOT NULL,
        unit TEXT NOT NULL DEFAULT 'kg',
        price REAL NOT NULL,
        location TEXT NOT NULL,
        image_url TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(farmer_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS purchase_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        crop_id INTEGER NOT NULL,
        buyer_id INTEGER NOT NULL,
        farmer_id INTEGER NOT NULL,
        quantity REAL NOT NULL,
        message TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(crop_id) REFERENCES crops(id),
        FOREIGN KEY(buyer_id) REFERENCES users(id),
        FOREIGN KEY(farmer_id) REFERENCES users(id)
    );
    """)
    # Safe upgrades for existing databases: do not delete users or crop listings.
    crop_columns = {row[1] for row in db.execute("PRAGMA table_info(crops)").fetchall()}
    if "quality" not in crop_columns:
        db.execute("ALTER TABLE crops ADD COLUMN quality TEXT NOT NULL DEFAULT 'Standard'")

    request_columns = {row[1] for row in db.execute("PRAGMA table_info(purchase_requests)").fetchall()}
    if "delivery_address" not in request_columns:
        db.execute("ALTER TABLE purchase_requests ADD COLUMN delivery_address TEXT NOT NULL DEFAULT ''")
    if "tracking_status" not in request_columns:
        db.execute("ALTER TABLE purchase_requests ADD COLUMN tracking_status TEXT NOT NULL DEFAULT 'Order placed'")
    if "tracking_updated_at" not in request_columns:
        db.execute("ALTER TABLE purchase_requests ADD COLUMN tracking_updated_at TIMESTAMP")

    db.executescript("""
    CREATE TABLE IF NOT EXISTS tracking_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id INTEGER NOT NULL,
        status TEXT NOT NULL,
        note TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(request_id) REFERENCES purchase_requests(id)
    );
    """)
    db.commit()
    db.close()


init_db()


# ---------------- HELPERS ----------------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def current_user():
    if not session.get("user_id"):
        return None
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


# ---------------- HOME ----------------

@app.route("/")
def index():
    db = get_db()
    crops = db.execute("""
        SELECT crops.*, users.name AS farmer_name
        FROM crops JOIN users ON crops.farmer_id = users.id
        WHERE crops.quantity > 0
        ORDER BY crops.created_at DESC LIMIT 6
    """).fetchall()

    stats = {
        "farmers": db.execute(
            "SELECT COUNT(*) FROM users WHERE role='farmer'"
        ).fetchone()[0],
        "buyers": db.execute(
            "SELECT COUNT(*) FROM users WHERE role='buyer'"
        ).fetchone()[0],
        "crops": db.execute(
            "SELECT COUNT(*) FROM crops WHERE quantity > 0"
        ).fetchone()[0]
    }
    return render_template("index.html", crops=crops, stats=stats)


# ---------------- AUTHENTICATION ----------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        phone = request.form.get("phone", "").strip()
        location = request.form.get("location", "").strip()

        if not name or not email or len(password) < 6:
            flash("Enter your name, email and a password of at least 6 characters.", "danger")
            return redirect(url_for("register"))

        if role not in ("farmer", "buyer"):
            flash("Please select Farmer or Buyer.", "danger")
            return redirect(url_for("register"))

        db = get_db()
        try:
            cursor = db.execute("""
                INSERT INTO users (name, email, password, role, phone, location)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, email, generate_password_hash(password),
                  role, phone, location))
            db.commit()
            session.clear()
            session["user_id"] = cursor.lastrowid
            session["role"] = role
            flash("Your account has been created successfully!", "success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("This email is already registered. Please log in.", "warning")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            flash("Welcome back, " + user["name"] + "!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    user_id = session["user_id"]
    role = session["role"]

    if role == "farmer":
        crops = db.execute("""
            SELECT * FROM crops WHERE farmer_id = ?
            ORDER BY created_at DESC
        """, (user_id,)).fetchall()

        incoming = db.execute("""
            SELECT r.*, c.name AS crop_name, u.name AS buyer_name
            FROM purchase_requests r
            JOIN crops c ON r.crop_id = c.id
            JOIN users u ON r.buyer_id = u.id
            WHERE r.farmer_id = ?
            ORDER BY r.created_at DESC
        """, (user_id,)).fetchall()

        return render_template(
            "farmer_dashboard.html", crops=crops, requests=incoming
        )

    orders = db.execute("""
        SELECT r.*, c.name AS crop_name, u.name AS farmer_name
        FROM purchase_requests r
        JOIN crops c ON r.crop_id = c.id
        JOIN users u ON r.farmer_id = u.id
        WHERE r.buyer_id = ?
        ORDER BY r.created_at DESC
    """, (user_id,)).fetchall()

    return render_template("buyer_dashboard.html", orders=orders)


# ---------------- MARKETPLACE ----------------

@app.route("/marketplace")
def marketplace():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    location = request.args.get("location", "").strip()
    sort = request.args.get("sort", "newest")

    sql = """
        SELECT c.*, u.name AS farmer_name
        FROM crops c JOIN users u ON c.farmer_id = u.id
        WHERE c.quantity > 0
    """
    params = []

    if search:
        sql += " AND (c.name LIKE ? OR c.description LIKE ?)"
        params.extend(["%" + search + "%", "%" + search + "%"])

    if category:
        sql += " AND c.category = ?"
        params.append(category)

    if location:
        sql += " AND c.location LIKE ?"
        params.append("%" + location + "%")

    if sort == "price_low":
        sql += " ORDER BY c.price ASC"
    elif sort == "price_high":
        sql += " ORDER BY c.price DESC"
    else:
        sql += " ORDER BY c.created_at DESC"

    crops = get_db().execute(sql, params).fetchall()
    return render_template(
        "marketplace.html",
        crops=crops,
        search=search,
        category=category,
        location=location,
        sort=sort
    )


# ---------------- ADD CROP ----------------

@app.route("/add-crop", methods=["GET", "POST"])
@role_required("farmer")
def add_crop():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        image_url = request.form.get("image_url", "").strip()
        quality = request.form.get("quality", "Standard").strip() or "Standard"

        try:
            quantity = float(request.form.get("quantity", "0"))
            price = float(request.form.get("price", "0"))
        except ValueError:
            flash("Enter valid numbers for quantity and price.", "danger")
            return redirect(url_for("add_crop"))

        unit = request.form.get("unit", "kg")
        if unit not in ("kg", "quintal"):
            unit = "kg"

        if not name or not category or not location or quantity <= 0 or price <= 0:
            flash("Please complete all required fields with valid values.", "danger")
            return redirect(url_for("add_crop"))

        get_db().execute("""
            INSERT INTO crops
            (farmer_id, name, category, description, quantity, unit,
             price, location, image_url, quality)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (session["user_id"], name, category, description,
              quantity, unit, price, location, image_url, quality))
        get_db().commit()

        flash("Your crop has been listed successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("add_crop.html")


# ---------------- CROP DETAILS ----------------

@app.route("/crop/<int:crop_id>")
def crop_details(crop_id):
    crop = get_db().execute("""
        SELECT c.*, u.name AS farmer_name, u.phone AS farmer_phone
        FROM crops c JOIN users u ON c.farmer_id = u.id
        WHERE c.id = ?
    """, (crop_id,)).fetchone()

    if crop is None:
        abort(404)

    related_crops = get_db().execute("""
        SELECT c.*, u.name AS farmer_name,
               CASE WHEN c.unit = 'quintal' THEN c.price / 100.0 ELSE c.price END AS price_per_kg
        FROM crops c JOIN users u ON c.farmer_id = u.id
        WHERE c.category = ? AND c.id != ? AND c.quantity > 0
        ORDER BY price_per_kg ASC LIMIT 5
    """, (crop["category"], crop_id)).fetchall()

    crop_price_per_kg = crop["price"] / 100.0 if crop["unit"] == "quintal" else crop["price"]
    return render_template("crop_details.html", crop=crop,
                           related_crops=related_crops,
                           crop_price_per_kg=crop_price_per_kg)


# ---------------- PURCHASE REQUEST ----------------

@app.route("/request-purchase/<int:crop_id>", methods=["POST"])
@role_required("buyer")
def request_purchase(crop_id):
    db = get_db()
    crop = db.execute(
        "SELECT * FROM crops WHERE id = ?", (crop_id,)
    ).fetchone()

    if crop is None:
        abort(404)

    if crop["farmer_id"] == session["user_id"]:
        flash("You cannot request your own crop.", "warning")
        return redirect(url_for("crop_details", crop_id=crop_id))

    try:
        quantity = float(request.form.get("quantity", "0"))
    except ValueError:
        quantity = 0

    delivery_address = request.form.get("delivery_address", "").strip()

    if len(delivery_address) < 12:
        flash("Please enter a complete delivery address (door number, street, town and PIN code).", "danger")
        return redirect(url_for("crop_details", crop_id=crop_id))

    if quantity <= 0 or quantity > crop["quantity"]:
        flash("Enter a valid quantity within the available stock.", "danger")
        return redirect(url_for("crop_details", crop_id=crop_id))

    db.execute("""
        INSERT INTO purchase_requests
        (crop_id, buyer_id, farmer_id, quantity, delivery_address,
         tracking_status, tracking_updated_at)
        VALUES (?, ?, ?, ?, ?, 'Order placed', CURRENT_TIMESTAMP)
    """, (crop_id, session["user_id"], crop["farmer_id"],
          quantity, delivery_address))
    request_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    db.execute("""
        INSERT INTO tracking_events (request_id, status, note)
        VALUES (?, 'Order placed', 'Buyer submitted a purchase request.')
    """, (request_id,))
    db.commit()

    flash("Purchase request sent with your delivery address!", "success")
    return redirect(url_for("dashboard"))


# ---------------- MANAGE REQUESTS ----------------

@app.route("/manage-request/<int:request_id>/<action>", methods=["POST"])
@role_required("farmer")
def manage_request(request_id, action):
    if action not in ("accept", "reject"):
        abort(400)

    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        purchase = db.execute("""
            SELECT * FROM purchase_requests
            WHERE id = ? AND farmer_id = ?
        """, (request_id, session["user_id"])).fetchone()

        if purchase is None or purchase["status"] != "Pending":
            db.rollback()
            flash("This request is no longer available.", "warning")
            return redirect(url_for("dashboard"))

        if action == "accept":
            stock = db.execute("""
                UPDATE crops
                SET quantity = quantity - ?
                WHERE id = ? AND farmer_id = ? AND quantity >= ?
            """, (purchase["quantity"], purchase["crop_id"],
                  session["user_id"], purchase["quantity"]))

            if stock.rowcount != 1:
                db.rollback()
                flash("Not enough stock is available to accept this request.", "danger")
                return redirect(url_for("dashboard"))

            status = "Accepted"
        else:
            status = "Rejected"

        db.execute("""
            UPDATE purchase_requests SET status = ?,
                tracking_status = CASE WHEN ? = 'Accepted' THEN 'Order accepted' ELSE tracking_status END,
                tracking_updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'Pending'
        """, (status, status, request_id))

        if status == "Accepted":
            db.execute("""
                INSERT INTO tracking_events (request_id, status, note)
                VALUES (?, 'Order accepted', 'Farmer accepted the purchase request.')
            """, (request_id,))

        db.commit()
        flash("Purchase request " + status.lower() + ".", "success")

    except Exception:
        db.rollback()
        app.logger.exception("Could not process purchase request")
        flash("Something went wrong. Please try again.", "danger")

    return redirect(url_for("dashboard"))


# ---------------- ORDER TRACKING ----------------

TRACKING_STEPS = [
    "Order accepted", "Packed", "Picked up",
    "In transit", "Out for delivery", "Delivered"
]


@app.route("/track/<int:request_id>")
@login_required
def track_order(request_id):
    db = get_db()
    if session["role"] == "buyer":
        order = db.execute("""
            SELECT r.*, c.name AS crop_name, c.location AS pickup_location,
                   u.name AS farmer_name
            FROM purchase_requests r
            JOIN crops c ON r.crop_id = c.id
            JOIN users u ON r.farmer_id = u.id
            WHERE r.id = ? AND r.buyer_id = ?
        """, (request_id, session["user_id"])).fetchone()
    else:
        order = db.execute("""
            SELECT r.*, c.name AS crop_name, c.location AS pickup_location,
                   u.name AS buyer_name
            FROM purchase_requests r
            JOIN crops c ON r.crop_id = c.id
            JOIN users u ON r.buyer_id = u.id
            WHERE r.id = ? AND r.farmer_id = ?
        """, (request_id, session["user_id"])).fetchone()

    if order is None:
        abort(404)

    events = db.execute("""
        SELECT * FROM tracking_events
        WHERE request_id = ? ORDER BY created_at ASC, id ASC
    """, (request_id,)).fetchall()

    return render_template("tracking.html", order=order, events=events,
                           tracking_steps=TRACKING_STEPS)


@app.route("/track/<int:request_id>/update", methods=["POST"])
@role_required("farmer")
def update_tracking(request_id):
    db = get_db()
    new_status = request.form.get("tracking_status", "").strip()
    if new_status not in TRACKING_STEPS:
        abort(400)

    order = db.execute("""
        SELECT * FROM purchase_requests
        WHERE id = ? AND farmer_id = ?
    """, (request_id, session["user_id"])).fetchone()

    if order is None:
        abort(404)
    if order["status"] != "Accepted":
        flash("Only accepted orders can be moved through delivery tracking.", "warning")
        return redirect(url_for("track_order", request_id=request_id))

    current = order["tracking_status"]
    allowed_next = TRACKING_STEPS[TRACKING_STEPS.index(current) + 1] if current in TRACKING_STEPS[:-1] else None
    if new_status != allowed_next:
        flash("Please update the next delivery milestone in order.", "warning")
        return redirect(url_for("track_order", request_id=request_id))

    db.execute("""
        UPDATE purchase_requests
        SET tracking_status = ?, tracking_updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND farmer_id = ?
    """, (new_status, request_id, session["user_id"]))
    db.execute("""
        INSERT INTO tracking_events (request_id, status, note)
        VALUES (?, ?, ?)
    """, (request_id, new_status, "Status updated by the farmer."))
    db.commit()

    flash("Order tracking updated: " + new_status, "success")
    return redirect(url_for("track_order", request_id=request_id))


# ---------------- REQUEST HISTORY ----------------

@app.route("/requests")
@login_required
def requests_page():
    db = get_db()

    if session["role"] == "farmer":
        items = db.execute("""
            SELECT r.*, c.name AS crop_name, u.name AS other_user
            FROM purchase_requests r
            JOIN crops c ON r.crop_id = c.id
            JOIN users u ON r.buyer_id = u.id
            WHERE r.farmer_id = ?
            ORDER BY r.created_at DESC
        """, (session["user_id"],)).fetchall()
    else:
        items = db.execute("""
            SELECT r.*, c.name AS crop_name, u.name AS other_user
            FROM purchase_requests r
            JOIN crops c ON r.crop_id = c.id
            JOIN users u ON r.farmer_id = u.id
            WHERE r.buyer_id = ?
            ORDER BY r.created_at DESC
        """, (session["user_id"],)).fetchall()

    return render_template("requests.html", requests=items)


@app.errorhandler(403)
def forbidden(error):
    return render_template(
        "error.html", code=403,
        message="You do not have permission to access this page."
    ), 403


@app.errorhandler(404)
def not_found(error):
    return render_template(
        "error.html", code=404,
        message="The page or crop you requested could not be found."
    ), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")

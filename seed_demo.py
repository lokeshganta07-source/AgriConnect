
import sqlite3
from werkzeug.security import generate_password_hash
from app import app

with app.app_context():
    db = sqlite3.connect(app.config["DATABASE"])

    demo_users = [
        ("Demo Farmer", "farmer@agriconnect.demo",
         generate_password_hash("Farmer@123"), "farmer",
         "9876543210", "Guntur"),
        ("Demo Buyer", "buyer@agriconnect.demo",
         generate_password_hash("Buyer@123"), "buyer",
         "9876543211", "Vijayawada")
    ]

    for user in demo_users:
        db.execute("""
            INSERT OR IGNORE INTO users
            (name, email, password, role, phone, location)
            VALUES (?, ?, ?, ?, ?, ?)
        """, user)

    farmer = db.execute(
        "SELECT id FROM users WHERE email = ?",
        ("farmer@agriconnect.demo",)
    ).fetchone()[0]

    demo_crops = [
        (farmer, "Fresh Tomatoes", "Vegetables",
         "Fresh farm-grown tomatoes.", 500, "kg", 25, "Guntur",
         "https://images.unsplash.com/photo-1546094096-0df4bcaaa337?w=900"),
        (farmer, "Premium Rice", "Grains",
         "Quality rice from local farms.", 1000, "kg", 42, "Guntur",
         "https://images.unsplash.com/photo-1586201375761-83865001e31c?w=900"),
        (farmer, "Fresh Mangoes", "Fruits",
         "Fresh seasonal mangoes.", 300, "kg", 65, "Guntur",
         "https://images.unsplash.com/photo-1553279768-865429fa0078?w=900")
    ]

    for crop in demo_crops:
        exists = db.execute("""
            SELECT id FROM crops
            WHERE farmer_id = ? AND name = ?
        """, (farmer, crop[1])).fetchone()

        if not exists:
            db.execute("""
                INSERT INTO crops
                (farmer_id, name, category, description, quantity,
                 unit, price, location, image_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, crop)

    db.commit()
    db.close()

print("Demo data created successfully!")
print("Farmer: farmer@agriconnect.demo / Farmer@123")
print("Buyer: buyer@agriconnect.demo / Buyer@123")

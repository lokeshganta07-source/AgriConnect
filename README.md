# AgriConnect

A full-stack agricultural marketplace prototype built with Flask, Flask-SQLAlchemy and SQLite.

## Features
- Farmer and buyer registration/login
- Farmer-owned crop listings with create, edit and delete
- Buyer marketplace with search, crop/category and location filters
- Price comparison (normalized to ₹/kg)
- Purchase requests with farmer accept/reject
- Stock deduction exactly once when a pending request is accepted
- Buyer and farmer order/request history
- Server-side role and ownership checks

## Local setup (Windows / VS Code)
1. Install Python 3.10 or newer and open this folder in VS Code.
2. Double-click `setup_windows.bat` (or run `py -3 -m venv .venv`, activate it, then `pip install -r requirements.txt` in the VS Code terminal).
3. Run `python seed_demo.py` to create demo accounts and sample produce (optional but useful for judging).
4. Double-click `run_windows.bat` (or run `python app.py`).
5. Open http://127.0.0.1:5000 in your browser.

The SQLite database is created automatically in `instance/agriconnect.db`.

## Demo workflow
For a fast demo, run `python seed_demo.py` and sign in with:
- Farmer: `farmer@agriconnect.demo` / `Farmer@123`
- Buyer: `buyer@agriconnect.demo` / `Buyer@123`

Use two browser profiles (or a normal and private window): publish/manage produce as the farmer, discover and request produce as the buyer, then return to the farmer to accept or reject the request. The buyer can then view order history.

## Notes
- Location filtering uses the location text entered by users; it is not live GPS.
- Prices are seller-entered and are not live market prices.
- Notifications are shown in the application, not sent by SMS/email.
- For production deployment, configure a persistent database and persistent upload storage. SQLite on ephemeral hosting storage is not durable.

import os, random
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, request, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin, LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

# --- Absolute paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
template_dir = os.path.join(BASE_DIR, "templates")
static_dir = os.path.join(BASE_DIR, "static")

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
app.config["SECRET_KEY"] = "supersecretkey"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///food_ordering.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)

# ------------------- MODELS -------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150))
    email = db.Column(db.String(150), unique=True)
    password = db.Column(db.String(150))
    role = db.Column(db.String(50), default="customer")  # customer/restaurant/admin

class Restaurant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150))
    location = db.Column(db.String(150))
    image = db.Column(db.String(150), default="food_001.jpg")
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"))

class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurant.id"))
    name = db.Column(db.String(150))
    price = db.Column(db.Float)
    description = db.Column(db.String(300))
    image = db.Column(db.String(150))
    rating = db.Column(db.Float, default=4.0)
    availability = db.Column(db.Boolean, default=True)

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_item.id"))
    quantity = db.Column(db.Integer, default=1)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurant.id"))
    total_price = db.Column(db.Float)
    status = db.Column(db.String(50), default="Pending")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"))
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_item.id"))
    quantity = db.Column(db.Integer)
    price = db.Column(db.Float)

# ------------------- LOGIN -------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ------------------- ROUTES -------------------
@app.route("/")
def index():
    restaurants = Restaurant.query.all()
    return render_template("index.html", restaurants=restaurants)

@app.route("/restaurant/<int:restaurant_id>")
def restaurant_page(restaurant_id):
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    menu_items = MenuItem.query.filter_by(restaurant_id=restaurant_id, availability=True).all()
    return render_template("restaurant.html", restaurant=restaurant, menu_items=menu_items)

@app.route("/add_to_cart/<int:item_id>")
@login_required
def add_to_cart(item_id):
    item = MenuItem.query.get_or_404(item_id)
    cart_item = Cart.query.filter_by(user_id=current_user.id, menu_item_id=item.id).first()
    if cart_item:
        cart_item.quantity += 1
    else:
        cart_item = Cart(user_id=current_user.id, menu_item_id=item.id, quantity=1)
        db.session.add(cart_item)
    db.session.commit()
    flash(f"Added {item.name} to cart!", "success")
    return redirect(request.referrer)

@app.route("/cart")
@login_required
def cart():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    total = sum([item.quantity * MenuItem.query.get(item.menu_item_id).price for item in cart_items])
    return render_template("cart.html", cart_items=cart_items, total=total)

@app.route("/checkout")
@login_required
def checkout():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    if not cart_items:
        flash("Cart is empty!", "danger")
        return redirect(url_for("index"))
    total = sum([item.quantity * MenuItem.query.get(item.menu_item_id).price for item in cart_items])
    restaurant_id = MenuItem.query.get(cart_items[0].menu_item_id).restaurant_id
    order = Order(user_id=current_user.id, restaurant_id=restaurant_id, total_price=total)
    db.session.add(order)
    db.session.commit()
    for item in cart_items:
        menu_item = MenuItem.query.get(item.menu_item_id)
        order_item = OrderItem(order_id=order.id, menu_item_id=menu_item.id,
                               quantity=item.quantity, price=menu_item.price)
        db.session.add(order_item)
        db.session.delete(item)  # remove from cart
    db.session.commit()
    flash("Order placed successfully!", "success")
    return redirect(url_for("order_history"))

@app.route("/order_history")
@login_required
def order_history():
    orders = Order.query.filter_by(user_id=current_user.id).all()
    return render_template("order_history.html", orders=orders)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        if User.query.filter_by(email=email).first():
            flash("Email already registered!", "danger")
            return redirect(url_for("register"))

        user = User(name=name, email=email, role=role)
        user.password = generate_password_hash(password)
        db.session.add(user)
        db.session.commit()
        flash("Registration successful! Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Login successful!", "success")
            return redirect(url_for("index"))
        else:
            flash("Invalid credentials!", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))

# ------------------- MAIN -------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()

        # Automatically create dummy restaurants and menu items with random food images
        food_images = os.listdir("static/images/food")
        if not Restaurant.query.first():
            for i in range(1, 6):  # 5 restaurants
                restaurant = Restaurant(name=f"Restaurant {i}", location=f"City {i}",
                                        image=random.choice(food_images))
                db.session.add(restaurant)
                db.session.commit()
                # Add 20 menu items per restaurant
                for j in range(1, 21):
                    menu_item = MenuItem(
                        restaurant_id=restaurant.id,
                        name=f"Food {i}-{j}",
                        price=round(random.uniform(50, 500), 2),
                        description="Delicious food item",
                        image=random.choice(food_images),
                        rating=round(random.uniform(3.5, 5.0), 1)
                    )
                    db.session.add(menu_item)
            db.session.commit()
            print("✅ Restaurants and Menu Items created with random images and ratings")

    app.run(debug=True)

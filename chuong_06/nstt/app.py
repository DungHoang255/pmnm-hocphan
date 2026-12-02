import os
import re
import uuid
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm, CSRFProtect
from flask_wtf.file import FileAllowed, FileField
from sqlalchemy import event, func, or_, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, String, Text, DateTime, Numeric, Integer
from werkzeug.utils import secure_filename
from wtforms import (
    StringField,
    TextAreaField,
    SelectField,
    IntegerField,
    DecimalField,
    RadioField,
    SubmitField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Email,
    Length,
    NumberRange,
    Optional,
    Regexp,
)
from PIL import Image, UnidentifiedImageError

BASE = Path(__file__).resolve().parent
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "development-change-this-key"),
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///bookstore.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=3 * 1024 * 1024,
    UPLOAD_FOLDER=str(BASE / "static" / "uploads"),
)


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)
db.init_app(app)
migrate = Migrate(app, db)
csrf = CSRFProtect(app)


@event.listens_for(Engine, "connect")
def sqlite_fk(connection, record):
    if connection.__class__.__module__.startswith("sqlite3"):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Category(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    books: Mapped[list["Book"]] = relationship(back_populates="category")


class Book(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    author: Mapped[str] = mapped_column(String(150), nullable=False)
    publisher: Mapped[str] = mapped_column(String(150), default="")
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    cover: Mapped[str | None] = mapped_column(String(100), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    category_id: Mapped[int] = mapped_column(ForeignKey("category.id"), nullable=False)
    category: Mapped[Category] = relationship(back_populates="books")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="book")


class Order(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    customer: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(10), nullable=False)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    note: Mapped[str] = mapped_column(String(1000), default="")
    payment: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Chờ xác nhận"
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    shipping: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    histories: Mapped[list["OrderHistory"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderHistory.id"
    )


class OrderItem(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order.id"), nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("book.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    order: Mapped[Order] = relationship(back_populates="items")
    book: Mapped[Book] = relationship(back_populates="items")


class OrderHistory(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    order: Mapped[Order] = relationship(back_populates="histories")


class CheckoutForm(FlaskForm):
    customer = StringField("Họ tên", validators=[DataRequired(), Length(max=120)])
    phone = StringField(
        "Số điện thoại",
        validators=[
            DataRequired(),
            Regexp(r"^0\d{9}$", message="SĐT phải gồm 10 chữ số và bắt đầu bằng 0."),
        ],
    )
    email = StringField("Email", validators=[Optional(), Email(), Length(max=150)])
    address = TextAreaField(
        "Địa chỉ giao hàng", validators=[DataRequired(), Length(max=300)]
    )
    note = TextAreaField("Ghi chú", validators=[Optional(), Length(max=1000)])
    payment = RadioField(
        "Thanh toán",
        choices=[("COD", "Tiền mặt khi nhận hàng"), ("BANK", "Chuyển khoản")],
        validators=[DataRequired()],
        default="COD",
    )
    submit = SubmitField("Xác nhận đặt hàng")


class BookForm(FlaskForm):
    title = StringField("Tên sách", validators=[DataRequired(), Length(max=200)])
    author = StringField("Tác giả", validators=[DataRequired(), Length(max=150)])
    publisher = StringField("Nhà xuất bản", validators=[Optional(), Length(max=150)])
    year = IntegerField(
        "Năm xuất bản",
        validators=[Optional(), NumberRange(min=1900, max=date.today().year)],
    )
    category_id = SelectField("Danh mục", coerce=int, validators=[DataRequired()])
    price = DecimalField(
        "Giá (đồng)", places=0, validators=[InputRequired(), NumberRange(min=1000)]
    )
    stock = IntegerField("Tồn kho", validators=[InputRequired(), NumberRange(min=0)])
    description = TextAreaField("Mô tả")
    cover = FileField(
        "Ảnh bìa",
        validators=[
            FileAllowed(["jpg", "jpeg", "png", "webp"], "Chỉ cho phép JPG, PNG, WEBP")
        ],
    )
    submit = SubmitField("Lưu")


@app.template_filter("vnd")
def vnd(value):
    return f"{int(value or 0):,}".replace(",", ".") + " đ"


@app.template_filter("datetime_vi")
def datetime_vi(value):
    return value.strftime("%d/%m/%Y %H:%M")


def cart_dict():
    cart = session.get("cart", {})
    return cart if isinstance(cart, dict) else {}


def cart_details():
    cart = cart_dict()
    ids = [int(k) for k in cart if str(k).isdigit()]
    books = (
        db.session.scalars(select(Book).where(Book.id.in_(ids))).all() if ids else []
    )
    rows, subtotal = [], Decimal(0)
    for book in books:
        qty = max(0, int(cart.get(str(book.id), 0)))
        if qty:
            amount = book.price * qty
            rows.append({"book": book, "qty": qty, "amount": amount})
            subtotal += amount
    return rows, subtotal


def delivery(subtotal):
    return Decimal(0) if subtotal >= 200000 else Decimal(20000)


@app.context_processor
def global_context():
    return {
        "cart_count": sum(
            max(0, int(v)) for v in cart_dict().values() if str(v).isdigit()
        ),
        "pending_count": db.session.scalar(
            select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
        )
        or 0,
    }


def safe_next(default):
    target = request.form.get("next", "")
    # Chỉ nhận đường dẫn nội bộ; tránh open redirect
    return (
        target
        if target.startswith("/") and not target.startswith("//") and "\\" not in target
        else url_for(default)
    )


def save_cover(file, old=None):
    if not file or not file.filename:
        return old
    extension = Path(secure_filename(file.filename)).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("Ảnh phải là JPG, PNG hoặc WEBP.")
    file.stream.seek(0, os.SEEK_END)
    length = file.stream.tell()
    file.stream.seek(0)
    if length > 2 * 1024 * 1024:
        raise ValueError("Ảnh tối đa 2 MB.")
    try:
        pic = Image.open(file.stream)
        pic.verify()
        file.stream.seek(0)
        pic = Image.open(file.stream)
        if pic.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Ảnh không đúng định dạng.")
    except (UnidentifiedImageError, OSError):
        raise ValueError("Tệp tải lên không phải ảnh hợp lệ.")
    file.stream.seek(0)
    new_name = uuid.uuid4().hex + extension
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    file.save(Path(app.config["UPLOAD_FOLDER"]) / new_name)
    return new_name


def remove_cover(name):
    if name:
        (Path(app.config["UPLOAD_FOLDER"]) / Path(name).name).unlink(missing_ok=True)


@app.get("/")
def home():
    return redirect(url_for("books"))


@app.get("/books")
def books():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category", type=int)
    stmt = select(Book).order_by(Book.id.desc())
    if q:
        stmt = stmt.where(or_(Book.title.ilike(f"%{q}%"), Book.author.ilike(f"%{q}%")))
    if category_id:
        stmt = stmt.where(Book.category_id == category_id)
    return render_template(
        "books.html",
        books=db.session.scalars(stmt).all(),
        categories=db.session.scalars(select(Category).order_by(Category.name)).all(),
        q=q,
        category_id=category_id,
    )


@app.get("/books/<int:book_id>")
def book_detail(book_id):
    book = db.get_or_404(Book, book_id)
    already = int(cart_dict().get(str(book.id), 0))
    return render_template(
        "book_detail.html", book=book, available=max(0, book.stock - already)
    )


@app.post("/cart/add/<int:book_id>")
def cart_add(book_id):
    book = db.get_or_404(Book, book_id)
    try:
        qty = int(request.form.get("quantity", "1"))
    except ValueError:
        qty = 0
    cart = cart_dict().copy()
    existing = int(cart.get(str(book_id), 0))
    if qty < 1 or qty > book.stock - existing:
        flash(f"Số lượng không hợp lệ hoặc {book.title} không đủ hàng.", "danger")
    else:
        cart[str(book_id)] = existing + qty
        session["cart"] = cart
        flash(f"Đã thêm {qty} × {book.title} vào giỏ hàng.", "success")
    return redirect(safe_next("books"))


@app.get("/cart")
def cart():
    rows, subtotal = cart_details()
    return render_template("cart.html", rows=rows, subtotal=subtotal)


@app.post("/cart/change/<int:book_id>/<action>")
def cart_change(book_id, action):
    book = db.get_or_404(Book, book_id)
    cart = cart_dict().copy()
    qty = int(cart.get(str(book_id), 0))
    if action == "plus":
        if qty >= book.stock:
            flash(f"{book.title} đã đạt mức tồn kho.", "danger")
        else:
            cart[str(book_id)] = qty + 1
    elif action == "minus":
        if qty <= 1:
            cart.pop(str(book_id), None)
        else:
            cart[str(book_id)] = qty - 1
    elif action == "remove":
        cart.pop(str(book_id), None)
    else:
        abort(404)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.post("/cart/clear")
def cart_clear():
    session.pop("cart", None)
    flash("Đã xoá giỏ hàng.", "info")
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    rows, subtotal = cart_details()
    if not rows:
        flash("Giỏ hàng trống. Hãy chọn sách trước.", "warning")
        return redirect(url_for("cart"))
    form = CheckoutForm()
    if form.validate_on_submit():
        # SQLite: bắt đầu giao dịch ghi sớm để tuần tự hóa kiểm tra và trừ kho.
        # Ứng dụng demo chạy SQLite một máy; production nên dùng DB có khóa hàng.
        rows, subtotal = cart_details()
        insufficient = [r["book"].title for r in rows if r["qty"] > r["book"].stock]
        if insufficient or not rows:
            flash(
                "Không đủ tồn kho: "
                + ", ".join(insufficient or ["Sách trong giỏ đã bị xoá"]),
                "danger",
            )
            return redirect(url_for("cart"))
        shipping = delivery(subtotal)
        order = Order(
            customer=form.customer.data.strip(),
            phone=form.phone.data,
            email=(form.email.data or "").strip() or None,
            address=form.address.data.strip(),
            note=(form.note.data or "").strip(),
            payment=form.payment.data,
            subtotal=subtotal,
            shipping=shipping,
            total=subtotal + shipping,
        )
        db.session.add(order)
        db.session.flush()
        for row in rows:
            b, qty = row["book"], row["qty"]
            # UPDATE có điều kiện bảo vệ stock khỏi số âm (concurrent checkout)
            updated = db.session.execute(
                update(Book)
                .where(Book.id == b.id, Book.stock >= qty)
                .values(stock=Book.stock - qty)
            )
            if updated.rowcount != 1:
                db.session.rollback()
                flash(f"{b.title} không đủ hàng. Vui lòng xem lại giỏ.", "danger")
                return redirect(url_for("cart"))
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    book_id=b.id,
                    title=b.title,
                    quantity=qty,
                    unit_price=b.price,
                )
            )
        db.session.add(OrderHistory(order_id=order.id, status="Chờ xác nhận"))
        db.session.commit()
        session.pop("cart", None)
        flash("Đặt hàng thành công!", "success")
        return redirect(url_for("order_success", order_id=order.id))
    return render_template(
        "checkout.html",
        form=form,
        rows=rows,
        subtotal=subtotal,
        shipping=delivery(subtotal),
        total=subtotal + delivery(subtotal),
    )


@app.get("/orders/<int:order_id>")
def order_success(order_id):
    return render_template("order_success.html", order=db.get_or_404(Order, order_id))


@app.get("/admin")
def admin():
    today = date.today()
    start = datetime(today.year, today.month, 1)
    stats = {
        "books": db.session.scalar(select(func.count(Book.id))) or 0,
        "pending": db.session.scalar(
            select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
        )
        or 0,
        "revenue": db.session.scalar(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.status == "Hoàn tất", Order.created_at >= start
            )
        )
        or 0,
        "low": db.session.scalar(select(func.count(Book.id)).where(Book.stock <= 5))
        or 0,
    }
    recent = db.session.scalars(select(Order).order_by(Order.id.desc()).limit(5)).all()
    low = db.session.scalars(
        select(Book).where(Book.stock <= 5).order_by(Book.stock)
    ).all()
    return render_template("admin_dashboard.html", stats=stats, recent=recent, low=low)


@app.get("/admin/books")
def admin_books():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", type=int)
    stock = request.args.get("stock", "")
    page = max(request.args.get("page", 1, type=int), 1)
    stmt = select(Book).order_by(Book.id.desc())
    if q:
        stmt = stmt.where(or_(Book.title.ilike(f"%{q}%"), Book.author.ilike(f"%{q}%")))
    if category:
        stmt = stmt.where(Book.category_id == category)
    if stock == "available":
        stmt = stmt.where(Book.stock > 0)
    elif stock == "low":
        stmt = stmt.where(Book.stock <= 5, Book.stock > 0)
    elif stock == "empty":
        stmt = stmt.where(Book.stock == 0)
    pagination = db.paginate(stmt, page=page, per_page=5, error_out=False)
    return render_template(
        "admin_books.html",
        pagination=pagination,
        q=q,
        category_id=category,
        stock=stock,
        categories=db.session.scalars(select(Category).order_by(Category.name)).all(),
    )


def setup_book_form(book=None):
    form = BookForm(obj=book)
    form.category_id.choices = [
        (c.id, c.name)
        for c in db.session.scalars(select(Category).order_by(Category.name))
    ]
    return form


@app.route("/admin/books/new", methods=["GET", "POST"])
def admin_book_new():
    form = setup_book_form()
    if form.validate_on_submit():
        return save_book(form)
    return render_template("admin_book_form.html", form=form, book=None)


@app.route("/admin/books/<int:book_id>/edit", methods=["GET", "POST"])
def admin_book_edit(book_id):
    book = db.get_or_404(Book, book_id)
    form = setup_book_form(book)
    if form.validate_on_submit():
        return save_book(form, book)
    return render_template("admin_book_form.html", form=form, book=book)


def save_book(form, book=None):
    title = form.title.data.strip()
    stmt = select(Book).where(func.lower(Book.title) == title.lower())
    if book:
        stmt = stmt.where(Book.id != book.id)
    if db.session.scalar(stmt):
        flash("Tên sách đã tồn tại.", "danger")
        return render_template("admin_book_form.html", form=form, book=book)
    old_cover = book.cover if book else None
    try:
        new_cover = save_cover(form.cover.data, old_cover)
    except ValueError as exc:
        flash(str(exc), "danger")
        return render_template("admin_book_form.html", form=form, book=book)
    if book is None:
        book = Book()
        db.session.add(book)
    book.title = title
    book.author = form.author.data.strip()
    book.publisher = (form.publisher.data or "").strip()
    book.year = form.year.data
    book.category_id = form.category_id.data
    book.price = form.price.data
    book.stock = form.stock.data
    book.description = form.description.data or ""
    book.cover = new_cover
    db.session.commit()
    if new_cover != old_cover:
        remove_cover(old_cover)
    flash("Đã lưu sách.", "success")
    return redirect(url_for("admin_books"))


@app.post("/admin/books/<int:book_id>/delete")
def admin_book_delete(book_id):
    book = db.get_or_404(Book, book_id)
    if (
        db.session.scalar(
            select(OrderItem.id).where(OrderItem.book_id == book_id).limit(1)
        )
        is not None
    ):
        flash("Sách đã có trong đơn hàng, không thể xoá.", "danger")
    else:
        cover = book.cover
        db.session.delete(book)
        db.session.commit()
        remove_cover(cover)
        flash("Đã xoá sách.", "success")
    return redirect(url_for("admin_books"))


@app.route("/admin/categories", methods=["GET", "POST"])
def admin_categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        if not name or len(name) > 100 or len(description) > 500:
            flash("Tên bắt buộc (≤100 ký tự), mô tả ≤500 ký tự.", "danger")
        elif (
            db.session.scalar(
                select(Category.id).where(func.lower(Category.name) == name.lower())
            )
            is not None
        ):
            flash("Danh mục đã tồn tại.", "danger")
        else:
            db.session.add(Category(name=name, description=description))
            db.session.commit()
            flash("Thêm danh mục thành công.", "success")
        return redirect(url_for("admin_categories"))
    rows = db.session.execute(
        select(Category, func.count(Book.id))
        .outerjoin(Book)
        .group_by(Category.id)
        .order_by(Category.name)
    ).all()
    return render_template("admin_categories.html", rows=rows)


@app.route("/admin/categories/<int:category_id>/edit", methods=["GET", "POST"])
def admin_category_edit(category_id):
    category = db.get_or_404(Category, category_id)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        stmt = select(Category.id).where(
            func.lower(Category.name) == name.lower(), Category.id != category_id
        )
        if not name or len(name) > 100 or len(description) > 500:
            flash("Thông tin danh mục không hợp lệ.", "danger")
        elif db.session.scalar(stmt) is not None:
            flash("Danh mục đã tồn tại.", "danger")
        else:
            category.name, category.description = name, description
            db.session.commit()
            flash("Đã cập nhật danh mục.", "success")
            return redirect(url_for("admin_categories"))
    return render_template("admin_category_edit.html", category=category)


@app.post("/admin/categories/<int:category_id>/delete")
def admin_category_delete(category_id):
    category = db.get_or_404(Category, category_id)
    count = (
        db.session.scalar(
            select(func.count(Book.id)).where(Book.category_id == category_id)
        )
        or 0
    )
    if count:
        flash(f'Không thể xoá "{category.name}": còn {count} sách.', "danger")
    else:
        db.session.delete(category)
        db.session.commit()
        flash("Đã xoá danh mục.", "success")
    return redirect(url_for("admin_categories"))


STATUSES = ["Chờ xác nhận", "Đang giao", "Hoàn tất", "Đã huỷ"]
NEXT_STATES = {
    "Chờ xác nhận": ["Đang giao", "Đã huỷ"],
    "Đang giao": ["Hoàn tất", "Đã huỷ"],
    "Hoàn tất": [],
    "Đã huỷ": [],
}


@app.get("/admin/orders")
def admin_orders():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    stmt = select(Order).order_by(Order.id.desc())
    if status in STATUSES:
        stmt = stmt.where(Order.status == status)
    if q:
        conditions = [Order.customer.ilike(f"%{q}%"), Order.phone.ilike(f"%{q}%")]
        if q.lstrip("#").isdigit():
            conditions.append(Order.id == int(q.lstrip("#")))
        stmt = stmt.where(or_(*conditions))
    pagination = db.paginate(stmt, page=page, per_page=10, error_out=False)
    count_value = (
        db.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    )
    total_value = (
        db.session.scalar(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.id.in_(select(stmt.subquery().c.id))
            )
        )
        or 0
    )
    counts = dict(
        db.session.execute(
            select(Order.status, func.count(Order.id)).group_by(Order.status)
        ).all()
    )
    return render_template(
        "admin_orders.html",
        pagination=pagination,
        status=status,
        q=q,
        statuses=STATUSES,
        counts=counts,
        count_value=count_value,
        total_value=total_value,
    )


@app.get("/admin/orders/<int:order_id>")
def admin_order_detail(order_id):
    order = db.get_or_404(Order, order_id)
    return render_template(
        "admin_order_detail.html", order=order, next_states=NEXT_STATES[order.status]
    )


@app.post("/admin/orders/<int:order_id>/status")
def admin_order_status(order_id):
    order = db.get_or_404(Order, order_id)
    desired = request.form.get("status", "")
    if desired not in NEXT_STATES[order.status]:
        flash("Không thể chuyển trạng thái theo yêu cầu.", "danger")
        return redirect(url_for("admin_order_detail", order_id=order.id))
    if desired == "Đã huỷ":
        for item in order.items:
            db.session.execute(
                update(Book)
                .where(Book.id == item.book_id)
                .values(stock=Book.stock + item.quantity)
            )
    order.status = desired
    db.session.add(OrderHistory(order_id=order.id, status=desired))
    db.session.commit()
    flash(f"Đã chuyển đơn #{order.id} sang {desired}.", "success")
    return redirect(url_for("admin_order_detail", order_id=order.id))


@app.errorhandler(413)
def upload_too_large(error):
    flash("Dung lượng gửi lên quá lớn (tối đa 3 MB mỗi yêu cầu).", "danger")
    return redirect(url_for("admin_books"))


if __name__ == "__main__":
    app.run(debug=True)

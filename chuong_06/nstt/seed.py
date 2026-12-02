from app import app, db, Category, Book
from sqlalchemy import select
from decimal import Decimal

categories = [
    "Lập trình",
    "Cơ sở dữ liệu",
    "Công cụ",
    "Mạng",
    "Kỹ năng lập trình",
    "Thiết kế",
]
books = [
    (
        "Lập trình Python cơ bản",
        "Nguyễn Văn A",
        "Đại học Huế",
        2024,
        95000,
        30,
        "Lập trình",
    ),
    ("Giáo trình Flask", "Miguel Grinberg", "OReilly", 2018, 120000, 20, "Lập trình"),
    ("Cơ sở dữ liệu", "Trần Văn B", "Giáo dục", 2022, 85000, 0, "Cơ sở dữ liệu"),
    ("Pro Git", "Scott Chacon", "Apress", 2014, 150000, 15, "Công cụ"),
    ("Mạng máy tính", "Lê Văn C", "Giáo dục", 2021, 110000, 12, "Mạng"),
    (
        "Clean Code",
        "Robert C. Martin",
        "Prentice Hall",
        2008,
        180000,
        5,
        "Kỹ năng lập trình",
    ),
]
with app.app_context():
    db.create_all()  # Sử dụng để khởi tạo nhanh nếu chưa dùng migration
    for name in categories:
        if not db.session.scalar(select(Category).where(Category.name == name)):
            db.session.add(Category(name=name, description=f"Sách thuộc nhóm {name}"))
    db.session.commit()
    for title, author, publisher, year, price, stock, cat in books:
        if not db.session.scalar(select(Book.id).where(Book.title == title)):
            category = db.session.scalar(select(Category).where(Category.name == cat))
            db.session.add(
                Book(
                    title=title,
                    author=author,
                    publisher=publisher,
                    year=year,
                    price=Decimal(price),
                    stock=stock,
                    category_id=category.id,
                    description=f"Tài liệu tham khảo: {title}.",
                )
            )
    db.session.commit()
    print("Đã thêm dữ liệu mẫu (không nhân đôi dữ liệu cũ).")

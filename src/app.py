import os
import sqlite3
from functools import wraps
from math import ceil
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "newsfeed.db"
PER_PAGE = 5

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key-for-real-use")


def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'admin'
            );
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS news_tags (
                news_id INTEGER NOT NULL REFERENCES news(id) ON DELETE CASCADE,
                tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
                PRIMARY KEY (news_id, tag_id)
            );
        """)
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD", "admin12345")
        exists = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if not exists:
            db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                (username, generate_password_hash(password))
            )
        count = db.execute("SELECT COUNT(*) AS n FROM news").fetchone()["n"]
        if count == 0:
            demo = [
                ("В городе открылась новая библиотека", "Новое пространство для чтения и встреч.",
                 "В городе открылось современное библиотечное пространство. Здесь доступны читальные места, мероприятия и образовательные встречи.", ["Город", "Образование"]),
                ("Студенты представили IT-проекты", "Участники показали собственные разработки.",
                 "На учебной выставке студенты представили проекты в области веб-разработки, автоматизации и информационных технологий.", ["Образование", "Технологии"]),
                ("Обновление общественного транспорта", "На маршруты вышли новые автобусы.",
                 "В рамках обновления транспортной системы на нескольких маршрутах начали работать новые автобусы.", ["Город"]),
                ("Как цифровые сервисы меняют повседневную жизнь", "Коротко о развитии полезных онлайн-сервисов.",
                 "Цифровые сервисы помогают быстрее получать информацию, записываться на услуги и решать повседневные задачи.", ["Технологии"]),
                ("В школе прошла научная конференция", "Участники обсудили учебные исследования.",
                 "На конференции были представлены доклады по естественным наукам, программированию и современным технологиям.", ["Образование"]),
                ("В регионе запустили экологическую инициативу", "Проект посвящён раздельному сбору отходов.",
                 "Новая инициатива направлена на повышение экологической грамотности и развитие пунктов раздельного сбора.", ["Общество"]),
                ("Новые возможности для начинающих разработчиков", "Подборка направлений для изучения.",
                 "Начинающим разработчикам доступны открытые учебные материалы, практические задания и сообщества по интересам.", ["Технологии", "Образование"]),
            ]
            for title, summary, content, tag_names in demo:
                cur = db.execute(
                    "INSERT INTO news (title, summary, content) VALUES (?, ?, ?)",
                    (title, summary, content)
                )
                news_id = cur.lastrowid
                for name in tag_names:
                    db.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
                    tag_id = db.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
                    db.execute("INSERT OR IGNORE INTO news_tags (news_id, tag_id) VALUES (?, ?)", (news_id, tag_id))


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            flash("Для этого действия войдите как администратор.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def get_news_tags(db, news_id):
    rows = db.execute("""
        SELECT t.id, t.name FROM tags t
        JOIN news_tags nt ON nt.tag_id = t.id
        WHERE nt.news_id = ? ORDER BY t.name
    """, (news_id,)).fetchall()
    return rows


@app.route("/")
def index():
    search = request.args.get("q", "").strip()
    tag_id = request.args.get("tag", type=int)
    page = max(request.args.get("page", 1, type=int), 1)

    where = []
    params = []
    if search:
        where.append("(n.title LIKE ? OR n.summary LIKE ? OR n.content LIKE ?)")
        pattern = f"%{search}%"
        params.extend([pattern, pattern, pattern])
    if tag_id:
        where.append("EXISTS (SELECT 1 FROM news_tags nt WHERE nt.news_id=n.id AND nt.tag_id=?)")
        params.append(tag_id)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    with get_db() as db:
        total = db.execute(f"SELECT COUNT(*) AS n FROM news n {where_sql}", params).fetchone()["n"]
        pages = max(ceil(total / PER_PAGE), 1)
        page = min(page, pages)
        offset = (page - 1) * PER_PAGE
        news = db.execute(
            f"SELECT n.* FROM news n {where_sql} ORDER BY n.created_at DESC, n.id DESC LIMIT ? OFFSET ?",
            params + [PER_PAGE, offset]
        ).fetchall()
        tags = db.execute("SELECT * FROM tags ORDER BY name").fetchall()
        items = [{"news": item, "tags": get_news_tags(db, item["id"])} for item in news]

    return render_template(
        "index.html", items=items, tags=tags, search=search, selected_tag=tag_id,
        page=page, pages=pages, total=total
    )


@app.route("/news/<int:news_id>")
def news_detail(news_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
        if item is None:
            abort(404)
        tags = get_news_tags(db, news_id)
    return render_template("detail.html", item=item, tags=tags)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["admin_id"] = user["id"]
            session["username"] = user["username"]
            flash("Вы вошли в систему.", "success")
            return redirect(url_for("index"))
        flash("Неверный логин или пароль.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Вы вышли из системы.", "success")
    return redirect(url_for("index"))


def save_tags(db, news_id, raw_tags):
    db.execute("DELETE FROM news_tags WHERE news_id = ?", (news_id,))
    names = sorted({part.strip() for part in raw_tags.split(",") if part.strip()})
    for name in names:
        db.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
        tag_id = db.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
        db.execute("INSERT INTO news_tags (news_id, tag_id) VALUES (?, ?)", (news_id, tag_id))


@app.route("/admin/news/new", methods=["GET", "POST"])
@admin_required
def add_news():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        summary = request.form.get("summary", "").strip()
        content = request.form.get("content", "").strip()
        raw_tags = request.form.get("tags", "")
        if not title or not summary or not content:
            flash("Заполните заголовок, краткое описание и текст новости.", "danger")
        elif len(title) > 200:
            flash("Заголовок не должен превышать 200 символов.", "danger")
         else:
            with get_db() as db:
                cur = db.execute(
                    "INSERT INTO news (title, summary, content) VALUES (?, ?, ?)",
                    (title, summary, content)
                )
                save_tags(db, cur.lastrowid, raw_tags)
            flash("Новость добавлена.", "success")
            return redirect(url_for("index"))
    return render_template("news_form.html", item=None, tag_text="")


@app.route("/admin/news/<int:news_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_news(news_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
        if item is None:
            abort(404)
        tags = get_news_tags(db, news_id)
        tag_text = ", ".join(tag["name"] for tag in tags)
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            summary = request.form.get("summary", "").strip()
            content = request.form.get("content", "").strip()
            if not title or not summary or not content:
                flash("Заполните все обязательные поля.", "danger")
            else:
                db.execute(
                    "UPDATE news SET title=?, summary=?, content=? WHERE id=?",
                    (title, summary, content, news_id)
                )
                save_tags(db, news_id, request.form.get("tags", ""))
                flash("Новость обновлена.", "success")
                return redirect(url_for("news_detail", news_id=news_id))
    return render_template("news_form.html", item=item, tag_text=tag_text)


@app.route("/admin/news/<int:news_id>/delete", methods=["POST"])
@admin_required
def delete_news(news_id):
    with get_db() as db:
        db.execute("DELETE FROM news WHERE id = ?", (news_id,))
    flash("Новость удалена.", "success")
    return redirect(url_for("index"))


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    init_db()
    app.run(debug=True)

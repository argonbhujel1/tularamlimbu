import hmac
import os
import secrets
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.utils import secure_filename

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-before-production")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

database_url = os.environ.get("DATABASE_URL", "sqlite:///tularam_local.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
if database_url.startswith("postgresql+psycopg://") and "sslmode=" not in database_url:
    database_url += ("&" if "?" in database_url else "?") + "sslmode=require"
app.config["SQLALCHEMY_DATABASE_URI"] = database_url

db = SQLAlchemy()
db.init_app(app)


class SiteSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    hero_image = db.Column(db.String(600), nullable=True)
    about_image = db.Column(db.String(600), nullable=True)
    work_ui_image = db.Column(db.String(600), nullable=True)
    work_video_image = db.Column(db.String(600), nullable=True)
    logo_url = db.Column(db.String(600), nullable=True)
    favicon_url = db.Column(db.String(600), nullable=True)


class PortfolioPost(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(100), nullable=False, default="Creative work")
    description = db.Column(db.Text, nullable=False, default="")
    image_url = db.Column(db.String(600), nullable=True)
    project_url = db.Column(db.String(600), nullable=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


def ensure_database():
    db.create_all()
    if not db.session.get(SiteSettings, 1):
        db.session.add(SiteSettings(id=1))
        db.session.commit()


def get_site_settings():
    try:
        ensure_database()
        return db.session.get(SiteSettings, 1)
    except Exception:
        db.session.rollback()
        app.logger.exception('Could not load site settings')
        return None


@app.context_processor
def inject_site_settings():
    return {'site_settings': get_site_settings()}


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def valid_csrf():
    token = session.get("csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    return bool(token and submitted and hmac.compare_digest(token, submitted))


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/about")
def about():
    return render_template("page.html", page="about", title="About")


@app.get("/services")
def services():
    return render_template("page.html", page="services", title="Expertise")


@app.get("/work")
def work():
    posts = []
    try:
        ensure_database()
        posts = PortfolioPost.query.order_by(PortfolioPost.created_at.desc()).all()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not load portfolio posts")
    return render_template("page.html", page="work", title="Selected Work", posts=posts)


@app.get("/contact")
def contact():
    return render_template("page.html", page="contact", title="Contact")


@app.get("/admin/login")
def admin_login():
    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))
    return render_template("admin/login.html")


@app.post("/admin/login")
def admin_login_submit():
    if not valid_csrf():
        abort(400)
    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD", "admin")
    submitted_user = request.form.get("username", "")
    submitted_password = request.form.get("password", "")
    if hmac.compare_digest(submitted_user, username) and hmac.compare_digest(submitted_password, password):
        session.clear()
        session["is_admin"] = True
        session["csrf_token"] = secrets.token_urlsafe(32)
        return redirect(url_for("admin_dashboard"))
    flash("Invalid username or password.", "error")
    return redirect(url_for("admin_login"))


@app.post("/admin/logout")
@admin_required
def admin_logout():
    if not valid_csrf():
        abort(400)
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin/appearance", methods=["GET", "POST"])
@admin_required
def admin_appearance():
    ensure_database()
    settings = db.session.get(SiteSettings, 1)
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        fields = ("hero_image", "about_image", "work_ui_image", "work_video_image", "logo_url", "favicon_url")
        for field in fields:
            value = request.form.get(field, "").strip()
            if value and not (value.startswith("https://") or value.startswith("http://") or value.startswith("/")):
                flash("Image links must start with https://, http:// or /.", "error")
                return render_template("admin/appearance.html", settings=settings)
            setattr(settings, field, value or None)
        db.session.commit()
        flash("Website images, logo and favicon updated.", "success")
        return redirect(url_for("admin_appearance"))
    return render_template("admin/appearance.html", settings=settings)


@app.get("/admin")
@admin_required
def admin_dashboard():
    try:
        ensure_database()
        posts = PortfolioPost.query.order_by(PortfolioPost.created_at.desc()).all()
        return render_template("admin/dashboard.html", posts=posts, db_ready=True)
    except Exception:
        db.session.rollback()
        app.logger.exception("Admin database connection failed")
        return render_template("admin/dashboard.html", posts=[], db_ready=False)


@app.route("/admin/posts/new", methods=["GET", "POST"])
@admin_required
def admin_post_new():
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        try:
            ensure_database()
            post = PortfolioPost(
                title=request.form.get("title", "").strip(),
                category=request.form.get("category", "Creative work").strip() or "Creative work",
                description=request.form.get("description", "").strip(),
                image_url=request.form.get("image_url", "").strip() or None,
                project_url=request.form.get("project_url", "").strip() or None,
            )
            if not post.title:
                flash("Please enter a title.", "error")
            else:
                db.session.add(post)
                db.session.commit()
                flash("Portfolio post published.", "success")
                return redirect(url_for("admin_dashboard"))
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save portfolio post")
            flash("Database is not ready. Check DATABASE_URL in your hosting environment.", "error")
    return render_template("admin/post_form.html", post=None, heading="Add portfolio post")


@app.route("/admin/posts/<int:post_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_post_edit(post_id):
    ensure_database()
    post = db.get_or_404(PortfolioPost, post_id)
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        post.title = request.form.get("title", "").strip()
        post.category = request.form.get("category", "").strip() or "Creative work"
        post.description = request.form.get("description", "").strip()
        post.image_url = request.form.get("image_url", "").strip() or None
        post.project_url = request.form.get("project_url", "").strip() or None
        if not post.title:
            flash("Please enter a title.", "error")
        else:
            db.session.commit()
            flash("Portfolio post updated.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("admin/post_form.html", post=post, heading="Edit portfolio post")


@app.post("/admin/posts/<int:post_id>/delete")
@admin_required
def admin_post_delete(post_id):
    if not valid_csrf():
        abort(400)
    ensure_database()
    post = db.get_or_404(PortfolioPost, post_id)
    db.session.delete(post)
    db.session.commit()
    flash("Portfolio post deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.context_processor
def inject_admin_csrf():
    if session.get("is_admin"):
        session.setdefault("csrf_token", secrets.token_urlsafe(32))
        return {"csrf_token": session["csrf_token"]}
    return {"csrf_token": session.setdefault("csrf_token", secrets.token_urlsafe(32))}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.errorhandler(404)
def not_found(_error):
    return render_template("page.html", page="notfound", title="Not Found"), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

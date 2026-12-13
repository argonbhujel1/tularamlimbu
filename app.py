import hmac
import base64
import os
import secrets
import uuid
from io import BytesIO
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
import json
import cloudinary
from cloudinary.utils import api_sign_request
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for, send_file
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.utils import secure_filename

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-before-production")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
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


class SiteAsset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_key = db.Column(db.String(120), unique=True, nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(80), nullable=False)
    image_data = db.Column(db.LargeBinary, nullable=False)


class SiteSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    hero_image = db.Column(db.String(600), nullable=True)
    about_image = db.Column(db.String(600), nullable=True)
    work_ui_image = db.Column(db.String(600), nullable=True)
    work_video_image = db.Column(db.String(600), nullable=True)
    logo_url = db.Column(db.String(600), nullable=True)
    favicon_url = db.Column(db.String(600), nullable=True)


class ExpertiseProject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    project_url = db.Column(db.String(1000), nullable=True)
    media_url = db.Column(db.String(1000), nullable=True)
    thumbnail_url = db.Column(db.String(1000), nullable=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


class JobExperience(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company = db.Column(db.String(180), nullable=False)
    logo_url = db.Column(db.String(600), nullable=True)
    role = db.Column(db.String(180), nullable=False)
    employment_type = db.Column(db.String(80), nullable=True)
    start_date = db.Column(db.String(40), nullable=True)
    end_date = db.Column(db.String(40), nullable=True)
    description = db.Column(db.Text, nullable=False, default="")
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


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
    # Add the company logo field to existing installations without losing saved experience records.
    columns = {column["name"] for column in __import__("sqlalchemy").inspect(db.engine).get_columns("job_experience")}
    if "logo_url" not in columns:
        db.session.execute(text("ALTER TABLE job_experience ADD COLUMN logo_url VARCHAR(600)"))
        db.session.commit()
    if not db.session.get(SiteSettings, 1):
        db.session.add(SiteSettings(id=1))
        db.session.commit()


ALLOWED_IMAGE_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".ico": "image/x-icon"
}
ALLOWED_VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}


def save_uploaded_image(upload, asset_key, allow_video=False):
    if not upload or not upload.filename:
        return None
    filename = secure_filename(upload.filename)
    extension = os.path.splitext(filename)[1].lower()
    allowed_types = {**ALLOWED_IMAGE_TYPES, **(ALLOWED_VIDEO_TYPES if allow_video else {})}
    if extension not in allowed_types:
        raise ValueError("Use MP4, WEBM or MOV for video, or JPG, PNG, WEBP, GIF and ICO for images.")
    data = upload.read(4 * 1024 * 1024 + 1)
    if not data:
        raise ValueError("The selected file is empty.")
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("Large files must be uploaded directly to Cloudinary.")
    mime_type = allowed_types[extension]
    if extension in ALLOWED_IMAGE_TYPES and not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a", b"RIFF")) and extension != ".ico":
        raise ValueError("The selected file does not look like a valid image.")
    asset = SiteAsset.query.filter_by(asset_key=asset_key).first()
    if asset is None:
        asset = SiteAsset(asset_key=asset_key, filename=filename, mime_type=mime_type, image_data=data)
        db.session.add(asset)
    else:
        asset.filename = filename
        asset.mime_type = mime_type
        asset.image_data = data
    return "/media/" + asset_key


@app.get("/media/<string:asset_key>")
def serve_media(asset_key):
    asset = SiteAsset.query.filter_by(asset_key=asset_key).first_or_404()
    return send_file(BytesIO(asset.image_data), mimetype=asset.mime_type, download_name=asset.filename, max_age=3600)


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
    def is_video_url(value):
        if not value:
            return False
        path = value.split("?", 1)[0].lower()
        if path.endswith((".mp4", ".webm", ".mov")):
            return True
        if path.startswith("/media/"):
            key = path.rsplit("/", 1)[-1]
            asset = SiteAsset.query.filter_by(asset_key=key).first()
            return bool(asset and asset.mime_type.startswith("video/"))
        return False
    return {"site_settings": get_site_settings(), "is_video_url": is_video_url}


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


@app.post("/admin/assets/<int:asset_id>/delete")
@admin_required
def admin_asset_delete(asset_id):
    if not valid_csrf():
        abort(400)
    asset = db.get_or_404(SiteAsset, asset_id)
    db.session.delete(asset)
    settings = db.session.get(SiteSettings, 1)
    media_url = "/media/" + asset.asset_key
    if settings:
        for field in ("hero_image", "about_image", "work_ui_image", "work_video_image", "logo_url", "favicon_url"):
            if getattr(settings, field) == media_url:
                setattr(settings, field, None)
    for post in PortfolioPost.query.filter_by(image_url=media_url).all():
        post.image_url = None
    db.session.commit()
    flash("Uploaded file deleted.", "success")
    return redirect(url_for("public_images"))


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/about")
def about():
    return render_template("page.html", page="about", title="About")


@app.get("/services")
def services():
    return render_template("page.html", page="services", title="Expertise")


@app.get("/expertise/<kind>")
def expertise_detail(kind):
    if kind not in ("uiux", "video"):
        abort(404)
    projects = []
    try:
        ensure_database()
        projects = ExpertiseProject.query.filter_by(kind=kind).order_by(ExpertiseProject.created_at.desc()).all()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not load expertise projects")
    title = "UI/UX Design" if kind == "uiux" else "Video Editing"
    return render_template("page.html", page="expertise_detail", kind=kind, projects=projects, title=title)


@app.get("/experience")
def experience():
    experiences = []
    try:
        ensure_database()
        experiences = JobExperience.query.order_by(JobExperience.is_current.desc(), JobExperience.created_at.desc()).all()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not load job experience")
    return render_template("page.html", page="experience", title="Job Experience", experiences=experiences)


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



@app.get('/images')
def public_images():
    assets = []
    posts = []
    settings = None
    try:
        ensure_database()
        assets = SiteAsset.query.order_by(SiteAsset.id.desc()).all()
        posts = PortfolioPost.query.order_by(PortfolioPost.created_at.desc()).all()
        settings = db.session.get(SiteSettings, 1)
    except Exception:
        db.session.rollback()
        app.logger.exception('Could not load public image gallery')
    slots = []
    defaults = [('Homepage portrait', 'tularam-profile.jpg'), ('About portrait', 'tularam-guitar.jpg'), ('Selected work — UI/UX', 'tularam-profile.jpg'), ('Selected work — Video', 'tularam-guitar.jpg'), ('Website logo', 'tl-mark.svg')]
    keys = ['hero_image', 'about_image', 'work_ui_image', 'work_video_image', 'logo_url']
    for (label, filename), key in zip(defaults, keys):
        value = getattr(settings, key, None) if settings else None
        slots.append({'title': label, 'url': value or url_for('static', filename='images/' + filename)})
    return render_template('images.html', assets=assets, posts=posts, slots=slots, title='Images')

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


@app.post("/admin/cloudinary/sign")
@admin_required
def admin_cloudinary_sign():
    if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf_token", "")):
        abort(400)
    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
    api_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    if not all((cloud_name, api_key, api_secret)):
        return {"ok": False, "error": "Cloudinary is not configured. Add CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET in Vercel."}, 503
    resource_type = request.json.get("resource_type", "image") if request.is_json else "image"
    if resource_type not in ("image", "video", "auto"):
        abort(400)
    folder = "tularam-portfolio/" + ("videos" if resource_type == "video" else "images")
    timestamp = int(__import__("time").time())
    params = {"timestamp": timestamp, "folder": folder}
    signature = api_sign_request(params, api_secret)
    return {"ok": True, "cloud_name": cloud_name, "api_key": api_key, "timestamp": timestamp, "folder": folder, "signature": signature, "resource_type": resource_type}

def mux_api_request(path, method="GET", payload=None):
    token_id = os.environ.get("MUX_TOKEN_ID", "").strip()
    token_secret = os.environ.get("MUX_TOKEN_SECRET", "").strip()
    if not token_id or not token_secret:
        raise RuntimeError("Mux is not configured. Add MUX_TOKEN_ID and MUX_TOKEN_SECRET in Vercel.")
    credentials = base64.b64encode((token_id + ":" + token_secret).encode()).decode()
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request("https://api.mux.com" + path, data=body, method=method,
                  headers={"Authorization": "Basic " + credentials, "Content-Type": "application/json"})
    with urlopen(req, timeout=30) as response:
        return json.loads(response.read(2_000_000).decode("utf-8"))


@app.post("/admin/mux/create-upload")
@admin_required
def admin_mux_create_upload():
    if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf_token", "")):
        abort(400)
    try:
        origin = request.host_url.rstrip("/")
        result = mux_api_request("/video/v1/uploads", "POST", {
            "cors_origin": origin,
            "timeout": 21600,
            "new_asset_settings": {"playback_policies": ["public"], "video_quality": "basic"}
        })
        data = result.get("data") or {}
        if not data.get("url") or not data.get("id"):
            raise RuntimeError("Mux did not return an upload URL.")
        return {"ok": True, "upload_url": data["url"], "upload_id": data["id"]}
    except Exception as error:
        app.logger.exception("Mux direct upload creation failed")
        return {"ok": False, "error": str(error)}, 503


@app.get("/admin/mux/upload-status/<string:upload_id>")
@admin_required
def admin_mux_upload_status(upload_id):
    if not upload_id or len(upload_id) > 100 or not all(ch.isalnum() for ch in upload_id):
        abort(400)
    try:
        upload = (mux_api_request("/video/v1/uploads/" + upload_id).get("data") or {})
        status = upload.get("status", "waiting")
        if status != "asset_created" or not upload.get("asset_id"):
            return {"ok": True, "status": status, "ready": False}
        asset = (mux_api_request("/video/v1/assets/" + upload["asset_id"]).get("data") or {})
        playback_ids = asset.get("playback_ids") or []
        playback = next((item.get("id") for item in playback_ids if item.get("policy") == "public" and item.get("id")), None)
        if not playback:
            return {"ok": True, "status": asset.get("status", "preparing"), "ready": False}
        return {"ok": True, "status": asset.get("status", "preparing"), "ready": True,
                "playback_url": "https://stream.mux.com/" + playback + ".m3u8",
                "thumbnail_url": "https://image.mux.com/" + playback + "/thumbnail.jpg"}
    except Exception as error:
        app.logger.exception("Mux upload status check failed")
        return {"ok": False, "error": str(error)}, 503


@app.post("/admin/appearance/upload")
@admin_required
def admin_appearance_upload():
    if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf_token", "")):
        abort(400)
    field = request.form.get("field", "")
    allowed_fields = {"hero_image", "about_image", "work_ui_image", "work_video_image", "logo_url", "favicon_url"}
    if field not in allowed_fields:
        abort(400)
    upload = request.files.get("file")
    try:
        uploaded_url = save_uploaded_image(upload, "site-" + field, allow_video=(field == "work_video_image"))
        db.session.commit()
        return {"ok": True, "url": uploaded_url}
    except ValueError as error:
        return {"ok": False, "error": str(error)}, 400


@app.route("/admin/appearance", methods=["GET", "POST"])
@admin_required
def admin_appearance():
    ensure_database()
    settings = db.session.get(SiteSettings, 1)
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        fields = ("hero_image", "about_image", "work_ui_image", "work_video_image", "logo_url", "favicon_url")
        try:
            for field in fields:
                upload = request.files.get(field + "_file")
                uploaded_url = save_uploaded_image(upload, "site-" + field, allow_video=(field == "work_video_image")) if upload and upload.filename else None
                value = uploaded_url or request.form.get(field, "").strip()
                if value and not (value.startswith("https://") or value.startswith("http://") or value.startswith("/")):
                    raise ValueError("Image links must start with https://, http:// or /.")
                setattr(settings, field, value or None)
            db.session.commit()
            flash("Website images, logo and favicon updated.", "success")
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
            settings = db.session.get(SiteSettings, 1)
            return render_template("admin/appearance.html", settings=settings)
        return redirect(url_for("admin_appearance"))
    return render_template("admin/appearance.html", settings=settings)


@app.route("/admin/experience/new", methods=["GET", "POST"])
@app.route("/admin/experience/<int:experience_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_experience_form(experience_id=None):
    ensure_database()
    item = db.get_or_404(JobExperience, experience_id) if experience_id else None
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        company = request.form.get("company", "").strip()
        role = request.form.get("role", "").strip()
        if not company or not role:
            flash("Company and job position are required.", "error")
        else:
            if item is None:
                item = JobExperience(company=company, role=role)
                db.session.add(item)
            item.company = company
            item.logo_url = request.form.get("logo_url", "").strip() or None
            logo_file = request.files.get("logo_file")
            if logo_file and logo_file.filename:
                item.logo_url = save_uploaded_image(logo_file, "experience-logo-" + (str(item.id) if item.id else uuid.uuid4().hex))
            item.role = role
            item.employment_type = request.form.get("employment_type", "").strip() or None
            item.start_date = request.form.get("start_date", "").strip() or None
            item.is_current = request.form.get("is_current") == "on"
            item.end_date = None if item.is_current else (request.form.get("end_date", "").strip() or None)
            item.description = request.form.get("description", "").strip()
            db.session.commit()
            flash("Job experience saved.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("admin/experience_form.html", item=item, heading="Edit job experience" if item else "Add job experience")


@app.post("/admin/experience/<int:experience_id>/delete")
@admin_required
def admin_experience_delete(experience_id):
    if not valid_csrf():
        abort(400)
    item = db.get_or_404(JobExperience, experience_id)
    db.session.delete(item)
    db.session.commit()
    flash("Job experience deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.get("/admin")
@admin_required
def admin_dashboard():
    try:
        ensure_database()
        posts = PortfolioPost.query.order_by(PortfolioPost.created_at.desc()).all()
        expertise_projects = ExpertiseProject.query.order_by(ExpertiseProject.created_at.desc()).all()
        experiences = JobExperience.query.order_by(JobExperience.is_current.desc(), JobExperience.created_at.desc()).all()
        return render_template("admin/dashboard.html", posts=posts, expertise_projects=expertise_projects, experiences=experiences, db_ready=True)
    except Exception:
        db.session.rollback()
        app.logger.exception("Admin database connection failed")
        return render_template("admin/dashboard.html", posts=[], expertise_projects=[], experiences=[], db_ready=False)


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
            image_file = request.files.get("image_file")
            if image_file and image_file.filename:
                post.image_url = save_uploaded_image(image_file, "project-" + uuid.uuid4().hex)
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
        image_file = request.files.get("image_file")
        if image_file and image_file.filename:
            post.image_url = save_uploaded_image(image_file, "project-" + uuid.uuid4().hex)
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



@app.route("/admin/expertise/new", methods=["GET", "POST"])
@app.route("/admin/expertise/<int:project_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_expertise_form(project_id=None):
    ensure_database()
    project = db.get_or_404(ExpertiseProject, project_id) if project_id else None
    if request.method == "POST":
        if not valid_csrf():
            abort(400)
        kind = request.form.get("kind", "uiux").strip()
        if kind not in ("uiux", "video"):
            abort(400)
        try:
            if project is None:
                project = ExpertiseProject(kind=kind, title="")
                db.session.add(project)
            project.kind = kind
            project.title = request.form.get("title", "").strip()
            project.description = request.form.get("description", "").strip()
            project.project_url = request.form.get("project_url", "").strip() or None
            project.thumbnail_url = request.form.get("thumbnail_url", "").strip() or None
            project.media_url = request.form.get("media_url", "").strip() or None
            upload = request.files.get("media_file")
            if upload and upload.filename:
                project.media_url = save_uploaded_image(upload, "expertise-" + uuid.uuid4().hex, allow_video=(kind == "video"))
            if not project.title:
                raise ValueError("Please enter a project title.")
            db.session.commit()
            flash("Expertise project saved.", "success")
            return redirect(url_for("admin_dashboard"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/expertise_form.html", project=project, heading="Edit expertise project" if project else "Add expertise project")


@app.post("/admin/expertise/<int:project_id>/delete")
@admin_required
def admin_expertise_delete(project_id):
    if not valid_csrf():
        abort(400)
    project = db.get_or_404(ExpertiseProject, project_id)
    db.session.delete(project)
    db.session.commit()
    flash("Expertise project deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/expertise/preview")
@admin_required
def admin_expertise_preview():
    if not valid_csrf():
        abort(400)
    target = request.form.get("url", "").strip()
    parsed = urlparse(target)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return {"ok": False, "error": "Enter a valid public website URL."}, 400
    try:
        api_url = "https://api.microlink.io/?url=" + quote(target, safe="") + "&screenshot=true&meta=true"
        req = Request(api_url, headers={"User-Agent": "TularamPortfolio/1.0"})
        with urlopen(req, timeout=12) as response:
            payload = json.loads(response.read(2000000).decode("utf-8"))
        data = payload.get("data") or {}
        screenshot = data.get("screenshot") or {}
        image = (screenshot.get("url") if isinstance(screenshot, dict) else None) or (data.get("image") or {}).get("url")
        return {"ok": bool(image), "image": image, "title": data.get("title") or "", "error": None if image else "Could not capture this website. Paste an image URL instead."}
    except Exception:
        app.logger.exception("Website preview capture failed")
        return {"ok": False, "error": "Automatic preview failed for this site. Paste an image URL or upload a thumbnail."}, 400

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

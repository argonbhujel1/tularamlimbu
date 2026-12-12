# Tularam Limbu — Personal Portfolio

Responsive portfolio for Tularam Limbu, UI/UX designer and video editor. Built with Flask, Jinja, HTML, CSS, JavaScript and PostgreSQL (Neon).

## Admin panel

- Admin URL: `/admin/login`
- Initial username: `admin`
- Initial password: `admin`
- Dashboard: create, edit and delete portfolio posts. Posts appear on the Selected Work page.

**Important:** Change the default password before making the site public. Set `ADMIN_USERNAME` and a strong `ADMIN_PASSWORD` in your hosting environment. Also set a long random `SECRET_KEY`.

## Vercel environment variables

Add these under Project → Settings → Environment Variables, then redeploy:

- `DATABASE_URL` — Neon PostgreSQL connection string (include the password; keep it private).
- `SECRET_KEY` — long random secret.
- `ADMIN_USERNAME` — desired admin username (defaults to `admin`).
- `ADMIN_PASSWORD` — strong admin password (defaults to `admin`; replace it).

The app converts Neon `postgres://` URLs to `postgresql://` and requests SSL. Tables are created automatically when the admin dashboard or work page first accesses the database. SQLite is used only as a local development fallback when DATABASE_URL is not set.

## Run locally

```powershell
py -m pip install -r requirements.txt
py app.py
```

Open http://127.0.0.1:5000.

## Deployment

- WSGI entry point: `app:app` (Gunicorn: `gunicorn app:app`).
- Vercel entry point: `api/index.py`.
- Domain: `trlimbu.com.np`.

## Structure

- `app.py` — Flask app, authentication, SQLAlchemy model and admin routes
- `templates/admin/` — login, dashboard and post editor
- `templates/page.html` — public pages including database-driven portfolio work
- `static/css/style.css` — visual system
- `static/js/main.js` — navigation and motion

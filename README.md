# Tularam Limbu — Personal Portfolio

Flask portfolio for a UI/UX designer and video editor. Includes public pages, a protected admin dashboard, project management, and contact inbox.

## Local setup (Windows PowerShell)

```powershell
cd trlimbu_portfolio
py -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set a strong `SECRET_KEY`. For local testing, SQLite is used automatically if `DATABASE_URL` is omitted.

```powershell
$env:FLASK_APP="app.py"
flask init-db
flask create-admin
flask run
```

Open `http://127.0.0.1:5000`.

## Production

- Set `SECRET_KEY` to a cryptographically random value.
- Set `DATABASE_URL` to a managed PostgreSQL connection string.
- Set `COOKIE_SECURE=true` when served over HTTPS.
- Set `FLASK_DEBUG=false`.
- Start with `gunicorn wsgi:app`.
- Run `flask init-db` once against the production database.
- Run `flask create-admin` once to create the admin login. Do not use a default password.
- Point `trlimbu.com.np` DNS to your hosting provider and add the domain in its dashboard.
- Use HTTPS and configure the provider's environment variables.
- Back up the database regularly.

## Routes

- `/` Home
- `/about` About
- `/work` Portfolio, with category filters
- `/contact` Contact form
- `/admin/login` Admin login
- `/admin` Dashboard
- `/admin/projects` Manage projects
- `/admin/messages` Contact inbox

## Content note

Only publish verified biography, experience, client names, skills, and project material. Replace the sample profile copy and social links in `templates/base.html` and `templates/index.html` before launch.
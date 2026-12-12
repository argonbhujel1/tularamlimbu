# Tularam Limbu — Personal Portfolio

A responsive personal portfolio for Tularam Limbu, a UI/UX designer and video editor. Built with Flask, Jinja, HTML, CSS and vanilla JavaScript. No admin panel, database, authentication or build step.

**Domain:** trlimbu.com.np

## Run locally (Windows PowerShell)

```powershell
py -m pip install -r requirements.txt
py app.py
```

Open http://127.0.0.1:5000.

## Deployment

- Python runtime: install dependencies from `requirements.txt`.
- WSGI entry point: `app:app` (Gunicorn: `gunicorn app:app`).
- Vercel entry point is included in `api/index.py` with `vercel.json`.
- Connect `trlimbu.com.np` in your hosting provider and configure DNS there.

## Before publishing

The biography is intentionally broad and does not invent work history or client claims. The portfolio artwork is illustrative placeholder work, not client case studies. Replace it with Tularam's real project screenshots, showreel and details when available. Add his preferred public email address to the contact link in `templates/index.html`; it is intentionally not guessed.

## Structure

- `app.py` — Flask application
- `api/index.py` — Vercel Python entry point
- `templates/index.html` — portfolio page
- `static/css/style.css` — responsive visual system
- `static/js/main.js` — navigation and motion

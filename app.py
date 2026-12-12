from flask import Flask, render_template
from pathlib import Path

app = Flask(__name__, template_folder="templates", static_folder="static")

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.errorhandler(404)
def not_found(_error):
    return render_template("index.html"), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

from flask import Flask, render_template

app = Flask(__name__, template_folder='templates', static_folder='static')

@app.get('/')
def home(): return render_template('index.html')
@app.get('/about')
def about(): return render_template('page.html', page='about', title='About')
@app.get('/services')
def services(): return render_template('page.html', page='services', title='Expertise')
@app.get('/work')
def work(): return render_template('page.html', page='work', title='Selected Work')
@app.get('/contact')
def contact(): return render_template('page.html', page='contact', title='Contact')
@app.get('/health')
def health(): return {'status': 'ok'}
@app.errorhandler(404)
def not_found(_error): return render_template('page.html', page='notfound', title='Not Found'), 404

if __name__ == '__main__': app.run(host='0.0.0.0', port=5000, debug=False)

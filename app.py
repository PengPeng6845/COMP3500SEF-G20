import os
import secrets

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('LMS_SECRET_KEY') or secrets.token_hex(32)
app.config['DATABASE'] = os.environ.get('LMS_DB') or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'lms.db'
)

from views import dashboard, appointments, common, reports, queue, admin

app.register_blueprint(dashboard.bp)
app.register_blueprint(appointments.bp)
app.register_blueprint(queue.bp)
app.register_blueprint(admin.bp)
app.register_blueprint(reports.bp)

common.init_app(app)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if common.current_user() is not None and request.method == 'GET':
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        username = (request.form.get('username') or '').strip().lower()
        password = request.form.get('password') or ''
        user = common.get_db().execute(
            "SELECT id, name, username, email, role, status, password_hash "
            "FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if user is None or not check_password_hash(user['password_hash'], password):
            flash('Incorrect username or password.', 'error')
            return render_template('login.html', username=username), 401
        if user['status'] != 'ACTIVE':
            flash('This account is suspended. Contact an administrator.', 'error')
            return render_template('login.html', username=username), 401

        session.clear()
        session['user_id'] = user['id']
        flash('Signed in as {}.'.format(user['name']), 'success')

        next_url = (request.form.get('next') or '').strip()
        if next_url.startswith('/') and not next_url.startswith('//'):
            return redirect(next_url)
        return redirect(url_for('dashboard.index'))

    return render_template('login.html')


@app.post('/logout')
def logout():
    session.clear()
    flash('Signed out.', 'success')
    return redirect(url_for('login'))


@app.template_filter('status_class')
def status_class_filter(status):
    classes = {
        'REQUESTED': 'pending',
        'CONFIRMED': 'confirmed',
        'CHECKED_IN': 'waiting',
        'WAITING': 'waiting',
        'CALLED': 'called',
        'IN_SERVICE': 'active',
        'COMPLETED': 'done',
        'DONE': 'done',
        'CANCELLED': 'cancelled',
        'NO_SHOW': 'cancelled',
        'SKIPPED': 'cancelled',
        'FREE': 'done',
        'BUSY': 'active',
    }
    return classes.get(status, '')

@app.template_filter('format_datetime')
def format_datetime_filter(dt_str):
    if not dt_str:
        return ''
    from datetime import datetime
    try:
        dt = datetime.strptime(dt_str, '%Y-%m-%d %H:%M')
        return dt.strftime('%Y-%m-%d %H:%M')
    except:
        return dt_str

if __name__ == '__main__':
    debug = os.environ.get('LMS_DEBUG', '').lower() in ('1', 'true', 'yes', 'on')
    app.run(debug=debug, host='0.0.0.0', port=5000)

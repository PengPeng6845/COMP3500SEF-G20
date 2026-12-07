import os
import secrets

from flask import Flask, abort, flash, redirect, request, session, url_for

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


@app.post('/switch-role')
def switch_role():
    role = (request.form.get('role') or '').strip().upper()
    if role not in common.ROLES:
        abort(400)
    session['role'] = role
    flash('Switched to {}.'.format(common.ROLE_LABELS[role]), 'success')
    return redirect(url_for('dashboard.index'))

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

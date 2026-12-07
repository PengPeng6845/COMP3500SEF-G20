from flask import Flask

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key-change-in-production'
app.config['DATABASE'] = 'lms.db'

from views import dashboard, appointments, common, reports, queue, admin

app.register_blueprint(dashboard.bp)
app.register_blueprint(appointments.bp)
app.register_blueprint(queue.bp)
app.register_blueprint(admin.bp)
app.register_blueprint(reports.bp)

common.init_app(app)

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
    app.run(debug=True, host='0.0.0.0', port=5000)

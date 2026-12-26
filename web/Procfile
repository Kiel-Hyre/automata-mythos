release: python3 manage.py migrate
web: gunicorn backend.wsgi --threads 20 --log-file -

# Read automatically by gunicorn (Render starts it from backend/).
# One process with four threads: several visitors are served at the same moment
# without using more memory than the free 512 MB instance has.
workers = 1
threads = 4
worker_class = 'gthread'
timeout = 60
keepalive = 5

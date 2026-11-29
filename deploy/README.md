# Deploying 3kpi

The site runs on its own Ubuntu 24.04 server (Oracle Cloud, 129.153.237.224), which `3kpi.icu` and `www.3kpi.icu` point at.

| Piece | Where |
|---|---|
| Code (a clone of this repo) | `/srv/3kpi/app` |
| Python virtualenv | `/srv/3kpi/venv` |
| Secrets (never in git) | `/etc/3kpi/env` |
| Django, run by gunicorn | systemd service `3kpi`, socket `/run/3kpi/gunicorn.sock` |
| Web server and HTTPS | nginx (`deploy/nginx-3kpi.conf`), certificate from Let's Encrypt via certbot |
| Admin | only on `127.0.0.1:8081` on the server, via SSH tunnel (see below) |
| Database | PostgreSQL 16 on the same server, database and user `threekpi` |

## Deploy

Push to `main` on GitHub, then:

```sh
ssh 3kpi /srv/3kpi/app/deploy/deploy.sh
```

This pulls the code, installs Python packages, runs migrations, collects static files, builds the React app, installs the service and nginx config from `deploy/`, and restarts. If any step fails it stops, and the old code keeps running.

To try a branch first: `ssh 3kpi /srv/3kpi/app/deploy/deploy.sh my-branch`. Run it again with no branch to go back to `main`.

## Admin

The Django admin is **not** on the public site (`https://www.3kpi.icu/admin` is a 404). nginx serves it only on `127.0.0.1:8081` on the server, which you reach through an SSH tunnel:

```sh
ssh -N -L 8081:127.0.0.1:8081 3kpi
```

Leave that running, and browse to <http://localhost:8081/admin/>. Press Ctrl+C to close the tunnel.

## Useful commands

```sh
ssh 3kpi sudo journalctl -u 3kpi -n 100 --no-pager     # app log (errors, requests)
ssh 3kpi sudo tail -n 50 /var/log/nginx/error.log      # web server errors
ssh 3kpi sudo systemctl restart 3kpi                   # restart the app only
ssh 3kpi 'cd /srv/3kpi/app && set -a && . /etc/3kpi/env && /srv/3kpi/venv/bin/python manage.py shell'
```

API tokens: in the admin under Auth Token > Tokens, or
`... manage.py drf_create_token <username>` (same environment setup as the shell command above).

## `/etc/3kpi/env`

Owned by root, group `ubuntu`, mode 640. One `NAME=value` per line:

```
DJANGO_SETTINGS_MODULE=db3k.settings_prod
DJANGO_SECRET_KEY=<long random string>
POSTGRES_PASSWORD=<the threekpi database user's password>
```

`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_HOST` and `POSTGRES_PORT` default to `threekpi`, `threekpi`, `localhost` and `5432`.

## One-time server setup (already done)

1. Packages: `nginx python3-venv git postgresql libpq-dev certbot nodejs npm`, plus a 2 GB swap file for frontend builds.
2. Firewall: ports 80 and 443 opened in iptables (saved to `/etc/iptables/rules.v4`). Oracle's subnet security list already allowed them.
3. Postgres: low-memory settings in `/etc/postgresql/16/main/conf.d/3kpi-lowmem.conf`, plus the `threekpi` user and database.
4. Code: `git clone https://github.com/jmitchell33/3kpi /srv/3kpi/app` and `python3 -m venv /srv/3kpi/venv`.
5. Secrets: `/etc/3kpi/env` as above.
6. Certificate: `certbot certonly --webroot -w /var/www/html -d 3kpi.icu -d www.3kpi.icu --deploy-hook "systemctl reload nginx"`. It renews automatically (systemd timer `certbot.timer`).
7. First `deploy.sh`, then `manage.py createsuperuser`.

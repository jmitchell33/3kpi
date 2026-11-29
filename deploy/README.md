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
| App user | `threekpi`: no shell, no sudo, can't write the code |
| Backups | nightly `pg_dump` to `/var/backups/3kpi`, 14 days kept (`3kpi-backup.timer`) |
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

## API access

- Anyone can read.
- Adding a record (POST) needs an API token. 3kdb's token should belong to a **non-staff** user.
- Changing or deleting a record by id (PUT, PATCH, DELETE) needs a **staff** account, so a leaked 3kdb token can't edit or wipe data.
- The live API is JSON only (the browsable HTML API is off), and lists come back 100 at a time (`?page_size=` up to 500).

## Backups

```sh
ssh 3kpi sudo ls -lh /var/backups/3kpi                       # list dumps
ssh 3kpi sudo systemctl start 3kpi-backup                    # take one now
ssh 3kpi sudo -u postgres pg_restore --clean --if-exists -d threekpi /var/backups/3kpi/<file>.dump
```

The dumps live on the same server, so they cover mistakes and bad deploys, not losing the server. Copy one off now and then: `scp 3kpi:/var/backups/3kpi/<file>.dump .` (it needs `sudo` to read, so copy it to `~` on the server first).

## Security

Hardening follows the OWASP Top 10 (2025):

| OWASP | What's in place |
|---|---|
| A01 Broken Access Control | Writes need a token, and edits/deletes need staff (`data/permissions.py`). Admin not public. Unknown host names and the bare IP get no answer. |
| A02 Security Misconfiguration | `DEBUG` off, `check --deploy` must pass on every deploy, browsable API off, `server_tokens off`, nothing listening except 22/80/443, rpcbind off, SSH key-only with no root login and no forwarding except `-L`. |
| A03 Software Supply Chain | Python packages pinned in `requirements.txt`, npm installs exactly what's in `package-lock.json` (`npm ci`), code comes only from GitHub over HTTPS with `--ff-only`. Check with `pip-audit -r requirements.txt` and `npm audit`. |
| A04 Cryptographic Failures | HTTPS only: TLS 1.2/1.3 with forward-secret ciphers, HSTS for 2 years, secure + HttpOnly cookies. Secrets live only in `/etc/3kpi/env`, never in git. Postgres passwords use scram-sha-256. |
| A05 Injection | Django ORM only (no raw SQL). React escapes output and the app uses no `innerHTML`. A strict Content-Security-Policy blocks inline and outside scripts. 3kdb builds JSON in Python, not in a shell. |
| A06 Insecure Design | Per-IP rate limits and connection limits in nginx, 1 MB request cap, pagination caps list size, gunicorn request limits and timeouts. |
| A07 Authentication Failures | Admin only through an SSH tunnel. Django's password validators. Admin sessions end after 8 hours or when the browser closes. |
| A08 Software/Data Integrity | Satchel posts save all or nothing. Deploy stops at the first failed step and the old code keeps serving. Nightly database backups. |
| A09 Logging & Alerting | App errors, refused hosts and CSRF failures go to `journalctl -u 3kpi`, every request is in the nginx access log. |
| A10 Exceptional Conditions | Bad input gets a 400 naming the field, never a traceback. Generic error pages, gunicorn restarts crashed workers, memory cap on the app. |

The app runs sandboxed by systemd (read-only filesystem, no privilege gain, no new capabilities, limited system calls). See `deploy/3kpi.service`.

Still worth doing:
- Turn on 2FA for the GitHub account, and protect `main` so nothing reaches the server without going through it.
- Copy backups off the server (Oracle Object Storage has a free tier).
- Upgrade the frontend build tools (Vite 5 → current). `npm audit` reports issues in Vite's dev server and build tools. They don't reach the live site, since the server only serves the built files, but upgrading needs Node 20+ and the server has Node 18.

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
8. SSH hardening in `/etc/ssh/sshd_config.d/10-3kpi-hardening.conf` (copy in `deploy/sshd-hardening.conf`), and `rpcbind` disabled: `sudo systemctl disable --now rpcbind.socket rpcbind.service`.

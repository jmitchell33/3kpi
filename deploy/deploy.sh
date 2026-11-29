#!/usr/bin/env bash
# Deploy the latest code from GitHub. Run on the server:
#   /srv/3kpi/app/deploy/deploy.sh            (main)
#   /srv/3kpi/app/deploy/deploy.sh <branch>   (another branch, to try it out)
# From a PC with the ssh alias set up:  ssh 3kpi /srv/3kpi/app/deploy/deploy.sh
#
# It stops at the first failure. The site keeps running the old code until the
# restart near the end, so a failed install, migration or build doesn't take it down.
set -euo pipefail

APP=/srv/3kpi/app
VENV=/srv/3kpi/venv

# Everything is in main(), and main runs on the last line. The git pull below can
# change this file, and bash reads a script as it goes, so this way the whole
# script is read before anything changes
main() {
    local branch="${1:-main}"
    cd "$APP"

    echo "== Code ($branch)"
    git fetch --prune origin
    git checkout -q "$branch"
    # --ff-only stops if the server copy was edited by hand, and doesn't overwrite it
    git pull -q --ff-only origin "$branch"
    git log -1 --format='   %h %s (%cr)'

    echo "== Python packages"
    "$VENV/bin/pip" install -q --disable-pip-version-check -r requirements.txt

    echo "== Database migrations"
    set -a; . /etc/3kpi/env; set +a
    "$VENV/bin/python" manage.py migrate --noinput
    "$VENV/bin/python" manage.py collectstatic --noinput -v0

    echo "== Frontend build"
    (cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build --silent)

    echo "== Django security check"
    "$VENV/bin/python" manage.py check --deploy --fail-level WARNING

    echo "== Service, backup and nginx config"
    # The app runs as its own user with no shell and no sudo (see deploy/3kpi.service)
    id threekpi >/dev/null 2>&1 || sudo useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin threekpi
    sudo install -d -m 700 -o postgres -g postgres /var/backups/3kpi
    sudo install -m 644 deploy/3kpi.service deploy/3kpi-backup.service deploy/3kpi-backup.timer /etc/systemd/system/
    sudo install -m 644 deploy/nginx-security-headers.conf /etc/nginx/snippets/3kpi-security-headers.conf
    sudo install -m 644 deploy/nginx-3kpi.conf /etc/nginx/sites-available/3kpi
    sudo ln -sfn /etc/nginx/sites-available/3kpi /etc/nginx/sites-enabled/3kpi
    sudo rm -f /etc/nginx/sites-enabled/default
    sudo nginx -t -q
    sudo systemctl daemon-reload
    sudo systemctl enable -q 3kpi
    sudo systemctl enable -q --now 3kpi-backup.timer

    echo "== Restart"
    sudo systemctl restart 3kpi
    sudo systemctl reload nginx

    echo "== Check"
    local code=""
    for _ in $(seq 1 15); do
        # sudo: only threekpi and nginx's group can open the socket
        code=$(sudo curl -s -o /dev/null -w '%{http_code}' --unix-socket /run/3kpi/gunicorn.sock \
            -H 'Host: www.3kpi.icu' -H 'X-Forwarded-Proto: https' http://localhost/api/ || true)
        [ "$code" = "200" ] && break
        sleep 1
    done
    if [ "$code" != "200" ]; then
        echo "   The API isn't answering (last status: ${code:-none}). Logs: sudo journalctl -u 3kpi -n 50"
        exit 1
    fi
    echo "   API is up. Deployed $(git log -1 --format=%h)"
}

main "$@"

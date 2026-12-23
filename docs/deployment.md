# JobPilot — Cloud deployment

Sprint 8 runs JobPilot independently of a developer laptop. The production stack uses Docker Compose on a VM. It does not require a paid host or a cloud account in this repository.

## Stack

`docker-compose.prod.yml` starts:

- `proxy` — HTTPS reverse proxy on ports 80 and 443
- `frontend` — production React build
- `api`, `worker`, `scheduler`
- `postgres`, `redis` — private network only, no published ports
- `backup` — scheduled PostgreSQL and document backups
- `monitor` — health and readiness checks with rotating logs

The local development stack remains `docker compose up --build`.

## Secrets

```bash
cp .env.production.example .env.production
# Replace every placeholder. Never commit .env.production.
```

Generate a password hash:

```bash
cd backend
python -m app.modules.auth.hash_password
```

Set `AUTH_PASSWORD_HASH` to that value and leave `AUTH_PASSWORD` empty. The hash uses colon separators so Docker Compose does not treat `$` as interpolation. Set `AUTH_SESSION_SECRET` to at least 32 random characters. Set a strong `POSTGRES_PASSWORD`. Avoid `$` in production secrets, or escape it as `$$` in the env file.

## Start

```bash
sh infrastructure/scripts/deploy.sh
```

Open `https://<host>`. The sign-in page appears before the workspace. HTTP redirects to HTTPS.

Health through the proxy:

```bash
curl -k https://127.0.0.1/api/v1/health
```

Without a public DNS name the proxy generates a self-signed certificate. Browsers will warn until a trusted certificate is installed. Let's Encrypt needs a public domain pointed at the VM; that is an operator step outside this repository.

Firewall the VM so only 80 and 443 are public. Do not publish 5432 or 6379.

## Backups and restore

The `backup` service writes timestamped directories under the `backups_data` volume.

Copy a backup to the host, then restore:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production cp backup:/backups/<stamp> ./restore-input
sh infrastructure/scripts/restore.sh ./restore-input
```

Test restore on a running stack:

```bash
export POSTGRES_USER=jobpilot POSTGRES_DB=jobpilot
sh infrastructure/scripts/test-restore.sh
```

## Monitoring and logs

Docker rotates container logs with `max-size=10m` and `max-file=5`. The monitor writes `/var/log/jobpilot/monitor.log` on the `monitor_logs` volume and rotates that file.

## Private documents

Production documents live on the `documents_data` volume at `/data/documents`. They are not served by nginx and are not committed to Git.

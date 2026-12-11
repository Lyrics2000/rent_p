# Putting Rentobay on the internet

You need a server with Docker (2 CPUs, 4 GB of memory and 40 GB of disk is a fine start), and a domain name.

## Once
1. Point the domain at the server: an `A` record for `rentobay.co.ke` and one for `www.rentobay.co.ke`, both with the address of the server.
   Let ports 80 and 443 through its firewall, and nothing else except SSH.
2. Copy the project to the server, and copy `.env.example` to `.env`. Fill in:
   - `DOMAIN`, the name without `https://`
   - `SECRET_KEY`, `DB_PASSWORD` and `BACKUP_PASSWORD`, each a new long random text. This makes one: `openssl rand -hex 32`
   - the email settings, and `ALERT_EMAIL`, where errors go
   - the M-Pesa settings, once Safaricom gave you live keys
3. Keep a copy of `BACKUP_PASSWORD` away from the server. Nobody can open the backups without it.
4. Start it:
   ```
   docker compose -f docker-compose.yml -f docker-compose.live.yml up -d --build
   ```
5. Make your own admin login:
   ```
   docker compose -f docker-compose.yml -f docker-compose.live.yml exec backend python manage.py createsuperuser
   ```
6. See if alerts arrive. This sends a test to `ALERT_EMAIL`:
   ```
   docker compose -f docker-compose.yml -f docker-compose.live.yml exec backend python manage.py sendtestemail --admins
   ```

The site gets its https certificate by itself, and renews it. Demo data and demo payments are always off on a live server.

## Update to a newer version
Get the new code and run the command of step 4 again. The site is away for about half a minute.

## Backups
Every night at 2 the database, the photos, and the IDs and title deeds go in one locked file in `backups/`. Files older than 14 days are removed.
You get an email when there was no good backup for more than 26 hours.

A backup on the same server does not help when the server is gone. To copy each one somewhere else too, such as Google Drive, Backblaze or S3:
```
docker compose -f docker-compose.yml -f docker-compose.live.yml run --rm backup rclone config
```
Give the place a name there, for example `away`, and write `BACKUP_REMOTE=away:rentobay` in `.env`. Then do step 4 again.

Make one now:
```
docker compose -f docker-compose.yml -f docker-compose.live.yml exec backup backup
```

Put one back. This replaces everything that is on the site now:
```
docker compose -f docker-compose.yml -f docker-compose.live.yml stop backend reminders
docker compose -f docker-compose.yml -f docker-compose.live.yml run --rm --no-deps backup restore rentobay-2026-12-11-0200.tar.gz.enc
docker compose -f docker-compose.yml -f docker-compose.live.yml up -d
```

On a new server, after the old one is lost: do steps 1 and 2 with the old `BACKUP_PASSWORD`, put the file in `backups/`, start only the database with `up -d db`, then use the last two commands above.

## Knowing that something is wrong
- Errors, a failing job, a nearly full disk and a missing backup are sent to `ALERT_EMAIL`. The same error comes at most once an hour.
- A server that is off cannot send an email. Let a free service such as UptimeRobot look at `https://your-domain/health/` every few minutes.
- The log: `docker compose -f docker-compose.yml -f docker-compose.live.yml logs -f backend`

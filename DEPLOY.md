## Deploy live (GitHub-connected host)

Repo is deploy-ready. No platform CLI is installed locally; deploy via a host dashboard connected to GitHub.

### Render (recommended quick path)
1. Push is already on `main`: https://github.com/mkulima-connect/MkulimaConnect
2. In Render: New + > Blueprint or Web Service, connect the GitHub repo.
3. Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
4. Start command: `daphne -b 0.0.0.0 -p $PORT MkulimaSystem.asgi:application`
5. Set env vars:
   - `SECRET_KEY` = strong random value
   - `DEBUG` = `False`
   - `ALLOWED_HOSTS` = `mavunodigital-ucyl.onrender.com,mavunodigital.onrender.com,www.mavunodigital.co.tz,mavunodigital.co.tz,mkulimaconnect-ucyl.onrender.com`
   - `CSRF_TRUSTED_ORIGINS` = `https://mavunodigital-ucyl.onrender.com,https://mavunodigital.onrender.com,https://www.mavunodigital.co.tz,https://mavunodigital.co.tz,https://mkulimaconnect-ucyl.onrender.com`
   - `PAYMENT_GATEWAY_ENABLED` = `False`
   - `REDIS_URL` = optional; set it when running multiple workers or instances
   - `AWS_STORAGE_BUCKET_NAME` + AWS credentials = optional; enables durable media uploads
6. Deploy. App should be live at the Render URL.

### Changing the `onrender.com` URL

`*.onrender.com` hostnames are assigned by Render from the service name, not by
this repository. To move from `mkulimaconnect-ucyl.onrender.com` to
`mavunodigital-ucyl.onrender.com`:

1. In the Render Dashboard open the service and go to **Settings → Name**.
2. Rename it to `mavunodigital-ucyl` and save. Render updates the
   `onrender.com` URL immediately; no deploy is required for the rename itself.
3. Confirm the new URL loads the app. The already-committed
   `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` values accept it (and keep the old host
   working for rollback).
4. If the service is managed by a Blueprint, update the `name:` field in
   `render.yaml` to `mavunodigital-ucyl` **after** the dashboard rename and push.
   Changing that field before the rename makes Render create a second service.
   The blueprint deletes nothing when a definition is removed, so the renamed
   service keeps its database and settings.

Render may append a random suffix if the requested name is already taken, so
verify the exact URL shown in the dashboard.

### Custom domain (`www.mavunodigital.co.tz`, optional)

`render.yaml` also declares `www.mavunodigital.co.tz`. This is optional; the
Render URL works without it. Render automatically redirects the root domain
(`mavunodigital.co.tz`) to the `www` host.

1. Register/delegate the domain. As of this change, `mavunodigital.co.tz` is not
   yet in the `.co.tz` DNS zone (queries return NXDOMAIN). Configure its
   nameservers with the registrar first.
2. At the DNS provider add:

   | Type | Name | Value |
   | --- | --- | --- |
   | `CNAME` | `www` | `mavunodigital-ucyl.onrender.com` (or the current Render URL) |
   | `A` | `@` | `216.24.57.1` |

   Remove any `AAAA` records for the domain. If the provider supports
   `ANAME`/`ALIAS` or CNAME flattening, use that for `@` instead of the `A`
   record.
3. In Render: service **Settings → Custom Domains**. Confirm
   `www.mavunodigital.co.tz` and its root-domain redirect are listed, then click
   **Verify** after DNS propagates. Render issues the TLS certificate.
4. Redeploy after changing `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` so Django
   accepts the new host. The blueprint sync applies these automatically on push
   when auto-sync is enabled; otherwise update them on the service's
   *Environment* page and deploy manually.

### Media storage
Render's local filesystem is ephemeral. To keep profile pictures, product images,
and notification uploads after a redeploy, configure an S3-compatible bucket:

- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_STORAGE_BUCKET_NAME`
- `AWS_S3_REGION_NAME`
- `AWS_S3_ENDPOINT_URL` (for Cloudflare R2 / DigitalOcean Spaces)
- `AWS_S3_CUSTOM_DOMAIN` (optional public bucket domain)

When `AWS_STORAGE_BUCKET_NAME` is set, Django switches the media storage backend
to S3 automatically. Static files continue to be served by WhiteNoise.

### Railway/other
Use the same build/start commands and env vars. Add Redis and set `REDIS_URL` only when running more than one process or instance. Configure S3-compatible storage for durable media.

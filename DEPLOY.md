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
   - `BREVO_API_KEY` = Brevo API key (preferred HTTPS relay; see below)
   - `EMAIL_HOST_USER` = Brevo login email, `EMAIL_HOST_PASSWORD` = Brevo SMTP key
     (SMTP fallback; see below)
   - `REDIS_URL` = optional; set it when running multiple workers or instances
   - `AWS_STORAGE_BUCKET_NAME` + AWS credentials = optional; enables durable media uploads
6. Deploy. App should be live at the Render URL.

### Notification emails

The service runs on Render's **Starter** plan, which allows outbound SMTP, but
Brevo may still reject SMTP connections from Render's shared outbound IPs with:

`SMTPAuthenticationError: (525, b'5.7.1 Unauthorized IP address')`

That means the SMTP credentials are accepted, but Brevo's **IP access /
allowlist policy** blocks the connecting IP. To fix it, choose one:

**Option A (recommended): use Brevo's HTTPS API instead of SMTP.**
HTTPS API calls avoid SMTP port blocks and SMTP IP restrictions:

1. Create/verify a Brevo account and verify the sender under **Senders, Domains
   & Dedicated IPs** (`ntapalahabibu@gmail.com` must be a verified sender).
2. In Brevo go to **SMTP & API > API keys**
   (`https://app.brevo.com/settings/keys/api`) and create an API key (starts
   with `xkeysib-...`). Give it transactional email access.
3. In the Render dashboard (Environment) set:
   - `BREVO_API_KEY` = the Brevo API key (do not commit it)
   - `DEFAULT_FROM_EMAIL` = `Mavuno Digital <ntapalahabibu@gmail.com>`
   - clear `EMAIL_WEBHOOK_URL` / `EMAIL_WEBHOOK_TOKEN` (webhook takes precedence)
4. Save/redeploy. The app automatically selects
   `notifications.email_backend.BrevoApiEmailBackend` when `BREVO_API_KEY` is
   set; then use the superuser **Email users** button on notification id `2`
   once. Do not resend after `emailed_at` is set.

**Option B: keep SMTP and allow Render's outbound IP in Brevo.**

- In Brevo, remove/disable the SMTP IP restriction, or add the static outbound
  IP assigned to the Render service (Render Dashboard > Outbound IPs) to
  Brevo's allowed IPs (Settings > Security / SMTP key IP restrictions).
- Keep `EMAIL_BACKEND` = `django.core.mail.backends.smtp.EmailBackend`,
  `EMAIL_HOST` = `smtp-relay.brevo.com`, `EMAIL_PORT` = `587`,
  `EMAIL_USE_TLS` = `True`, `EMAIL_HOST_USER` = Brevo SMTP login,
  `EMAIL_HOST_PASSWORD` = Brevo SMTP key (`xsmtpsib-...`), and
  `DEFAULT_FROM_EMAIL` = `Mavuno Digital <ntapalahabibu@gmail.com>`.
- Clear `BREVO_API_KEY`, `EMAIL_WEBHOOK_URL`, and `EMAIL_WEBHOOK_TOKEN`.
- Save/redeploy, then click **Email users** once for notification id `2`.

Backend precedence: `EMAIL_WEBHOOK_URL` > `BREVO_API_KEY` > SMTP.

### Password recovery via Brevo

Password reset links also use the active email backend above (Brevo HTTPS API
when `BREVO_API_KEY` is set). Users click **Forgot password?** on
`/accounts/login/`, enter the email used at signup, and receive a reset link
from the verified `DEFAULT_FROM_EMAIL` sender
(`Mavuno Digital <ntapalahabibu@gmail.com>`). If Brevo rejects a reset email,
the form now displays a friendly error instead of silently pretending to send
it, so check `BREVO_API_KEY`, sender verification, and Render logs.

Render's **free** web services block outbound SMTP on ports 25, 465 and 587
(`OSError: [Errno 101] Network is unreachable`). On a free instance, relay mail
through a tiny Google Apps Script web app over HTTPS instead:

1. Open https://script.google.com → **New project**.
2. Paste `docs/gmail_webhook.gs` into `Code.gs` and replace `SHARED_TOKEN` with
   a random secret (the same value goes into `EMAIL_WEBHOOK_TOKEN`).
3. **Deploy → New deployment → Web app**: *Execute as* = **Me**,
   *Who has access* = **Anyone**. Authorize the Gmail send permission.
4. Copy the deployment URL (ends in `/exec`) into `EMAIL_WEBHOOK_URL` on Render,
   add the token as `EMAIL_WEBHOOK_TOKEN`, and redeploy.
5. `EMAIL_WEBHOOK_FROM_NAME` defaults to "Mavuno Digital".

Setting `EMAIL_WEBHOOK_URL` switches `EMAIL_BACKEND` to
`notifications.email_backend.WebhookEmailBackend` automatically, overriding the
SMTP settings.

Superusers get an **Email users** button on each notification. Recipients
follow the notification's audience and region; admins are not emailed their
own broadcasts, and each notification is sent once (tracked by `emailed_at`).

### Changing the `onrender.com` URL

A service's `onrender.com` subdomain is fixed when Render creates the service
and is derived from the name at that moment. Renaming a service in the dashboard
**does not** change its URL (verified on this project), so to move to a new
`onrender.com` address you must let Render create a new service with the desired
name:

1. Update the `name:` field under `services:` in `render.yaml` to the desired
   service name (here `mavunodigital-ucyl`).
2. If a placeholder service already holds that name, delete it in the Render
   Dashboard first (**Settings → Delete Web Service**). Free the name before the
   next Blueprint sync.
3. Commit and push. The Blueprint sync creates the new service with
   `https://<name>.onrender.com`; if the subdomain is already taken by another
   Render account, Render appends a random suffix, so check the URL shown in the
   dashboard.
4. Set any `sync: false` secrets (such as `SUPERUSER_PASSWORD`) on the new
   service in **Environment**, then delete the old service once the new URL
   returns 200. The database and its data are reused because both services read
   `DATABASE_URL` from the same `mkulimaconnect-db` database.

`ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` already accept the new host, and old
hosts stay allowed so rollback keeps working during the switch.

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

### Product image moderation (OpenAI)

Farmer product images are reviewed before posting in two passes:

1. `omni-moderation-latest` via `POST /v1/moderations` (free on OpenAI) blocks
   sexual content, violence, self-harm, hate, etc.
2. A vision classifier via `POST /v1/chat/completions` (default
   `IMAGE_CLASSIFICATION_MODEL=gpt-6-luna`, chosen because `gpt-4.1-mini` shuts
   down on 14 Jan 2027) blocks political, religious, non-agriculture, or
   Tanzania social-media-law-violating content.

`gpt-6-luna` costs about $0.10 per 1M input tokens and $0.50 per 1M output
tokens (~$0.0001 per image), so $5 of credit covers roughly 50,000 images.

Setup on Render:

1. Sign in at https://platform.openai.com and create a key at
   https://platform.openai.com/api-keys (`sk-...` or `sk-proj-...`).
   **Note:** OpenAI API billing is separate from a ChatGPT Plus subscription.
   Add a small prepaid credit balance at
   https://platform.openai.com/settings/organization/billing/overview.
2. In Render Dashboard > `mavunodigital-ucyl` > **Environment**, set:
   - `OPENAI_API_KEY` = the OpenAI API key (secret; never commit it)
   - `IMAGE_MODERATION_REQUIRED` = `True`
   - `IMAGE_CLASSIFICATION_MODEL` = `gpt-6-luna` (or leave unset to use default)
   - `OPENAI_BASE_URL` = leave unset unless using an OpenAI-compatible proxy
3. Save (Render redeploys automatically). Verify by logging in as a farmer:
   - an agriculture photo (e.g. tomatoes/maize) should be accepted;
   - a non-agriculture or political/religious/sexual image should be rejected
     with a clear error message.

If `OPENAI_API_KEY` is empty or OpenAI is unreachable while
`IMAGE_MODERATION_REQUIRED=True`, uploads fail closed (users are asked to try
again later) rather than letting unreviewed images through.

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

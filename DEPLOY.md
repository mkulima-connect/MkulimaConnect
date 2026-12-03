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
   - `ALLOWED_HOSTS` = `<your-service>.onrender.com`
   - `CSRF_TRUSTED_ORIGINS` = `https://<your-service>.onrender.com`
   - `PAYMENT_GATEWAY_ENABLED` = `False`
   - `REDIS_URL` = optional; set it when running multiple workers or instances
   - `AWS_STORAGE_BUCKET_NAME` + AWS credentials = optional; enables durable media uploads
6. Deploy. App should be live at the Render URL.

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

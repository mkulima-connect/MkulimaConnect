// Google Apps Script web app that relays notification emails from the Django
// app over HTTPS (Render's free tier blocks outbound SMTP).
//
// 1. Replace SHARED_TOKEN with the EMAIL_WEBHOOK_TOKEN value from Render.
// 2. Deploy > New deployment > Web app
//      Execute as: Me
//      Who has access: Anyone
// 3. Copy the /exec URL into EMAIL_WEBHOOK_URL in Render.

const SHARED_TOKEN = 'PASTE_THE_TOKEN_HERE';
const DEFAULT_FROM_NAME = 'Mavuno Digital';

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return reply({ ok: false, error: 'empty request' });
    }

    const data = JSON.parse(e.postData.contents);
    if (data.token !== SHARED_TOKEN) {
      return reply({ ok: false, error: 'unauthorized' });
    }

    const recipients = []
      .concat(data.to || [], data.bcc || [], data.cc || [])
      .filter(function (address) {
        return typeof address === 'string' && address.indexOf('@') > 0;
      });

    if (!recipients.length) {
      return reply({ ok: false, error: 'no recipients' });
    }

    GmailApp.sendEmail(recipients[0], data.subject || '(no subject)', data.body || '', {
      bcc: recipients.slice(1).join(','),
      name: data.from_name || DEFAULT_FROM_NAME,
      replyTo: (data.reply_to && data.reply_to[0]) || undefined,
    });

    return reply({ ok: true, sent: recipients.length });
  } catch (err) {
    return reply({ ok: false, error: String(err) });
  }
}

function reply(payload) {
  return ContentService.createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
}

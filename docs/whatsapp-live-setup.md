# Zuban AI — WhatsApp Cloud API live setup checklist

**Chunk 10 status:** integration code and offline tests are implemented. This guide is an operator checklist; no Meta app, business asset, credential, public URL, or live API call was created or used while preparing this package.

## 1. What the code now supports

- `GET /webhook/whatsapp`: Meta verification handshake with constant-time verify-token comparison.
- `POST /webhook/whatsapp`: raw-body `X-Hub-Signature-256` HMAC-SHA256 validation, request-size limit, typed Meta event parsing, status acknowledgement, and duplicate-message suppression.
- Text, interactive quick-reply, and audio (when a TTS adapter supplies a Meta media ID) outbound payloads.
- Async Meta Graph API message client with Bearer token authentication, bounded timeout, transient-error retry/backoff, `Retry-After` handling, and sanitized errors.
- Incoming text/audio processing connected to outbound reply delivery when both `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` are configured.
- Persistent inbound idempotency table `whatsapp_inbound_messages`. It stores the Meta message ID, a SHA-256 sender hash, processing/delivery status, and timestamps; it does not store the raw sender number or message text.
- Safe structured logs. Access tokens, app secrets, verify tokens, signatures, phone/recipient fields, sender IDs, and message content are excluded.
- A standalone `scripts/test_whatsapp_live.py` script. Its default is Meta's `hello_world` template; `--dry-run` validates/prints the payload without a network call.

### Runtime settings

| Variable | Required | Notes |
|---|---:|---|
| `WHATSAPP_VERIFY_TOKEN` | Yes for Meta GET verification | Generate a random value; it is not the App Secret. |
| `WHATSAPP_APP_SECRET` | Yes for production POST webhooks | Meta App Settings → Basic. Used only for HMAC signature verification. |
| `WHATSAPP_ACCESS_TOKEN` | Yes for outbound messages | Store a System User token in Secret Manager; never commit it. |
| `WHATSAPP_PHONE_NUMBER_ID` | Yes for outbound messages | Meta-provided phone number ID, not the visible phone number. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | Recommended | WABA ID; used for operator/deployment configuration. |
| `WHATSAPP_GRAPH_API_VERSION` | No | Default `v27.0` (Meta's latest Graph API version listed on 8 Dec 2026); re-check Meta's changelog before go-live. |
| `WHATSAPP_API_TIMEOUT_SECONDS` | No | Default 5 seconds; valid range is greater than 0 through 60. |
| `WHATSAPP_MAX_RETRIES` | No | Default 1 retry; valid range 0–5. |
| `WHATSAPP_RETRY_BASE_SECONDS` | No | Default 0.5 seconds; exponential backoff is bounded. |
| `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS` | No | Local development only. Production ignores this opt-in and always requires a valid signature. Set `false` in production. |
| `WHATSAPP_WEBHOOK_MAX_BODY_BYTES` | No | Default 1 MiB. |
| `WHATSAPP_DEDUPE_LEASE_SECONDS` | No | Default 300 seconds for reclaiming abandoned processing claims. |

The Graph API version is configurable. Meta's version changelog: <https://developers.facebook.com/docs/graph-api/changelog/versions/>.

## 2. Create the Meta application

1. Open [Meta for Developers — My Apps](https://developers.facebook.com/apps/) and sign in.
2. Select **Create App**.
3. Choose the Business-related app type/use case appropriate for WhatsApp Business Platform. Meta may change the exact onboarding labels.
4. Enter an app name such as **Zuban AI**.
5. Associate the appropriate business portfolio if Meta asks for one.
6. Complete app creation and open the app dashboard.

## 3. Add WhatsApp and obtain test assets

1. In the app dashboard, find **WhatsApp** under products/use cases and choose **Set Up**.
2. Follow the WhatsApp Business Platform onboarding flow.
3. Create or select a WhatsApp Business Account (WABA).
4. Open the WhatsApp API Setup / Getting Started panel.
5. Select the Meta-provided test business phone number.
6. Record the **Phone Number ID** and **WhatsApp Business Account ID**. These are different from the visible test phone number.
7. Add your own WhatsApp number as an approved test recipient and complete the verification step sent by Meta.
8. Send Meta's `hello_world` template from the API Setup panel to confirm that the test number and recipient are connected.

Do not use an arbitrary customer number for the initial test. Use a recipient explicitly added and verified in the Meta test-number setup.

## 4. Generate a long-lived server access token

A temporary token in the API Setup panel is suitable for the first manual test only. For a server deployment, use a System User token:

1. Open the associated business portfolio in **Meta Business Settings**.
2. Open **Users → System Users** and create/select a System User with the minimum role needed to manage the integration.
3. Assign the Zuban AI app and the relevant WhatsApp Business Account / messaging assets to that System User.
4. Generate a System User access token for the Zuban AI app.
5. Grant the required permissions:
   - `whatsapp_business_messaging`
   - `whatsapp_business_management`
6. If Meta's current asset flow requires an additional business-management permission for the exact operations you enable, grant only that documented permission.
7. Review the token's expiration, assigned assets, and permissions. Do not assume a token is perpetual merely because it is called permanent/long-lived.
8. Store the token directly in Google Secret Manager or another approved secret store. Never paste it into this chat, Git, `.env.example`, a screenshot, or a log.

Meta may require business verification, app review, or additional production onboarding for broader production use. Follow the requirements shown for your actual business/app rather than assuming the test-number setup is production approval.

## 5. Obtain the App Secret and create the Verify Token

1. In the Meta app dashboard, open **App Settings → Basic**.
2. Reveal and copy the **App Secret**. This is separate from the access token and verify token.
3. Generate your own random webhook verification token. For example, on a trusted local machine:

   ```bash
   openssl rand -hex 32
   ```

4. Store the App Secret as `WHATSAPP_APP_SECRET` and your generated value as `WHATSAPP_VERIFY_TOKEN` in the approved secret store.
5. Do not reuse the App Secret as the Verify Token.

## 6. Prepare the public HTTPS callback safely

Meta needs a publicly reachable HTTPS callback. The main application currently contains the dashboard and evaluation APIs, so **do not make `zuban_ai.main:app` public**.

Chunk 10 provides a separate entry point, `zuban_ai.webhook_app:app`, that mounts only:

- `GET /webhook/whatsapp`
- `POST /webhook/whatsapp`
- `GET /health/live`
- `GET /health/ready`

Recommended Cloud Run layout:

- **Main service:** `zuban_ai.main:app`, private Cloud Run invocation; retains dashboard and evaluation APIs.
- **Webhook service:** `zuban_ai.webhook_app:app`, separate service and public HTTPS URL; no dashboard or evaluation routes are mounted.
- Both services use the approved database connection. The webhook service requires the `whatsapp_inbound_messages` table.
- The webhook service uses HMAC signature checks for POST requests and a separate Verify Token for GET verification. Cloud Run public invocation is limited to this webhook-only service.

Files prepared for operator review:

- `deploy/gcp/service-whatsapp-webhook.yaml`
- `deploy/gcp/deploy_whatsapp_webhook.sh`
- `deploy/gcp/service.yaml` (private main application)
- `deploy/gcp/deploy.sh` (private main application)

The webhook deployment script refuses to run unless `CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES` is explicitly set. This package did not run it. Review the IAM policy, service identity, database access, secrets, ingress, scaling, and monitoring before setting that confirmation variable.

After an authorized deployment, obtain the webhook service's HTTPS URL from Cloud Run. The callback URL will be:

```text
https://YOUR-WHATSAPP-WEBHOOK-SERVICE-URL/webhook/whatsapp
```

The exact URL cannot be known until the service is deployed. A localhost URL, private Cloud Run URL, or untrusted tunnel is not a production callback URL.

## 7. Configure the Meta webhook

1. Open the Meta app dashboard and select **WhatsApp → Configuration** (or the current Webhooks configuration panel).
2. Enter the public HTTPS callback URL from section 6.
3. Enter the exact `WHATSAPP_VERIFY_TOKEN` value stored for the webhook service.
4. Click **Verify and Save**. Meta sends a GET request; Zuban AI compares the token and returns `hub.challenge` unchanged.
5. Subscribe to the **`messages`** webhook field.
6. Confirm the WhatsApp Business Account is subscribed to the application in the WhatsApp configuration / account subscription panel.
7. Send a test message from the approved recipient and inspect sanitized Cloud Run logs and the response in WhatsApp.

The callback endpoint must be reachable from Meta over HTTPS. POST webhook notifications must include a valid `X-Hub-Signature-256` signature derived from the exact raw request body and App Secret.

## 8. Configure the runtime environment

Required secret resources for the production webhook service:

- `DATABASE_URL`
- `WHATSAPP_VERIFY_TOKEN`
- `WHATSAPP_APP_SECRET`
- `WHATSAPP_ACCESS_TOKEN`

Non-secret/runtime configuration:

- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_BUSINESS_ACCOUNT_ID`
- `WHATSAPP_GRAPH_API_VERSION=v27.0` (verify latest version before go-live)
- `WHATSAPP_API_TIMEOUT_SECONDS=5`
- `WHATSAPP_MAX_RETRIES=1`
- `WHATSAPP_RETRY_BASE_SECONDS=0.5`
- `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=false`
- `WHATSAPP_WEBHOOK_MAX_BODY_BYTES=1048576`
- `WHATSAPP_DEDUPE_LEASE_SECONDS=300`
- `ENVIRONMENT=production`

`deploy/gcp/setup_secrets.sh` creates secret resource names only. It does not create secret versions or values. Grant the webhook runtime service account access only to the secrets it needs.

### Database schema step

Chunk 10 adds the `whatsapp_inbound_messages` table. The application does not run DDL during request handling. After reviewing/backup of the target database, run the approved additive schema bootstrap (`python -m zuban_ai.db_init`) as a one-off job before enabling the webhook service. SQLAlchemy `create_all()` creates missing tables but does not alter existing tables; it is not a general migration framework.

## 9. Send the first controlled live test message

After all Meta assets, credentials, database schema, and the public callback are configured:

1. Ensure the test recipient is approved in Meta.
2. Load the credentials into the local private environment or Cloud Run Secret Manager. Do not commit them.
3. From the repository root, run the default template test:

   ```bash
   python scripts/test_whatsapp_live.py --to YOUR_APPROVED_RECIPIENT_NUMBER
   ```

   The script sends the `hello_world` template using `en_US` by default.
4. To validate without sending anything:

   ```bash
   python scripts/test_whatsapp_live.py --to YOUR_APPROVED_RECIPIENT_NUMBER --dry-run
   ```

5. A free-form text test is available with `--text "Your test message"`, but free-form business-initiated messages are subject to WhatsApp's customer-service window rules. Outside the open 24-hour service window, use an approved message template.
6. Confirm the returned Meta message ID and actual receipt on the recipient's WhatsApp. A successful HTTP response alone is not proof that a human recipient saw the message.

## 10. Retry, idempotency, and operational limitations

- Inbound Meta message IDs are claimed in the database. Processed messages are not processed or replied to again when Meta retries the same webhook event.
- Failed or abandoned processing claims can be reclaimed after the configured lease.
- Transient outbound HTTP/network errors are retried with bounded backoff. `Retry-After` delays are capped at five seconds to keep webhook response time bounded. Permanent 4xx errors (except retryable statuses such as 429/408) are not retried.
- A network timeout can be ambiguous: Meta may have accepted a send even if the client did not receive its response. The Graph API send operation does not provide an exactly-once guarantee here, so a retry after an ambiguous timeout can theoretically create a duplicate outbound message.
- Outbound send attempts are synchronous and bounded by the configured timeout/retry settings. Large webhook batches or sustained traffic should be moved behind a durable Cloud Tasks/Pub/Sub worker before production scale; that queue service is not provisioned by this package.
- The existing session store and rate limiter are process-local. They are not shared across Cloud Run instances. Use Redis/shared state and distributed abuse controls before relying on multi-instance conversation continuity or rate limits.
- The existing ASR/TTS adapters are still unavailable/fake. Audio inbound can be transcribed only when a real ASR provider is integrated; audio outbound requires a real TTS/media-upload path returning a valid Meta media ID.
- Logs contain operational metadata only. Do not enable HTTP wire/debug logging for requests carrying Bearer tokens.

## 11. What still requires your Meta account or a public URL

| Item | Can be completed in this source package? |
|---|---|
| FastAPI webhook and Graph API client code | Yes |
| Offline mocked tests | Yes |
| Create Meta app / WABA / phone number | No — your Meta account |
| Generate System User access token | No — your Meta Business Settings |
| Obtain App Secret | No — your Meta app |
| Approve a test recipient / production number | No — your Meta account and phone access |
| Deploy a public HTTPS webhook-only Cloud Run service | No — your GCP project and explicit deployment approval |
| Configure Meta callback and subscribe `messages` | No — requires public URL and Meta app access |
| Verify real inbound/outbound delivery | No — requires credentials, public URL, and a real recipient |

## Official references

- [Meta for Developers — My Apps](https://developers.facebook.com/apps/)
- [WhatsApp Business Platform documentation](https://developers.facebook.com/docs/whatsapp/)
- [WhatsApp Cloud API — Get Started](https://developers.facebook.com/docs/whatsapp/cloud-api/get-started)
- [Graph API versions and changelog](https://developers.facebook.com/docs/graph-api/changelog/versions/)
- [Meta Webhooks documentation](https://developers.facebook.com/docs/graph-api/webhooks/)

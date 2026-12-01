# Payment Gateway Setup

This app accepts one-time 90-day payments only. It does not create automatic renewals. Never place provider secrets in `frontend/.env`, `VITE_*` variables, browser storage, or source control.

## Environment variables

Set these only in the backend environment:

```env
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=
PAYPAL_CLIENT_ID=
PAYPAL_CLIENT_SECRET=
PAYPAL_WEBHOOK_ID=
PAYPAL_MODE=sandbox
FRONTEND_BASE_URL=http://127.0.0.1:5173
```

`backend/.env.example` contains variable names and non-secret local URL defaults. Leave payment credentials empty to keep checkout disabled.

## Razorpay — India, INR 99

1. Create or use a Razorpay merchant account and select **Test Mode**.
2. Generate test API credentials. Set `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` on the backend only.
3. Create a webhook in Razorpay Test Mode pointing to:

   `https://<backend-host>/api/v1/subscription/webhooks/razorpay`

   With the current Vercel multi-service routing, the production-shaped URL is `https://deutsch-lernen-ai.vercel.app/api/v1/subscription/webhooks/razorpay`. Use the exact Preview domain when testing Preview.
4. Set the webhook secret in the Razorpay dashboard and the same value as `RAZORPAY_WEBHOOK_SECRET` in the backend environment.
5. Subscribe to `payment.captured`, `payment.failed`, `order.paid`, `payment.refunded`, and `refund.processed` where available for the account. The receiver validates the HMAC signature against the **raw** request bytes and uses Razorpay's event ID for idempotency.
6. The browser callback does not activate access by itself. The backend checks the callback signature and fetches the payment to confirm captured state, order ID, INR currency, and ₹99 amount.

The Razorpay key ID is returned to the browser because Checkout requires it. The key secret and webhook secret are never returned.

## PayPal — outside India, local currency equivalent of USD 10

1. Create a PayPal Developer sandbox app and obtain its client ID and secret.
2. Set `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, and `PAYPAL_MODE=sandbox` on the backend.
3. Create a PayPal webhook for this URL:

   `https://<backend-host>/api/v1/subscription/webhooks/paypal`

   Current Vercel production-shaped URL: `https://deutsch-lernen-ai.vercel.app/api/v1/subscription/webhooks/paypal`. Use the precise Preview hostname for Preview.
4. Subscribe to `CHECKOUT.ORDER.APPROVED`, `CHECKOUT.PAYMENT-APPROVAL.REVERSED`, `PAYMENT.CAPTURE.COMPLETED`, `PAYMENT.CAPTURE.DENIED`, `PAYMENT.CAPTURE.REFUNDED`, and `PAYMENT.CAPTURE.REVERSED` where supported.
5. Copy the webhook ID assigned by PayPal into `PAYPAL_WEBHOOK_ID`. The backend verifies each event through PayPal's Verify Webhook Signature REST API before idempotency or event processing.
6. On approval, the backend captures the order and checks the completed capture amount and selected local currency before creating access.

International prices use the selected billing country's current tender currency and a Frankfurter reference rate for the $10 USD base price. The rate date and source are shown beside the quote, cached for up to six hours, and stored with the order. Country-to-currency mapping and currency decimal precision come from the pinned Babel/CLDR dataset. The UI quote is bound to the signed-in account for ten minutes; order creation accepts that server-stored quote ID, never a client amount or currency. PayPal currently supports a limited set of checkout currencies; if the selected local currency is unsupported or a rate is unavailable, the server rejects the quote instead of silently charging in another currency. Confirm PayPal currency support and receiving preferences for the merchant account before enabling checkout.

For a production PayPal app, configure production credentials and `PAYPAL_MODE=live` only in the Production backend environment. Do not use a sandbox webhook ID with a live app.

## Local development

1. Start MongoDB, Ollama, the FastAPI backend, and Vite using the existing project instructions.
2. Configure test/sandbox credentials in the ignored `backend/.env` file. Restart the backend after changing it.
3. Set `FRONTEND_BASE_URL` to `http://127.0.0.1:5173`.
4. Visit `/subscription`, choose and confirm the billing country, then complete provider sandbox checkout.
5. Provider webhooks require a provider-reachable HTTPS endpoint; `localhost` is not reachable by Razorpay or PayPal. For webhook testing, use a temporary secure tunnel that the provider permits, or use Preview. Never expose a live secret through a tunnel or test endpoint.
6. Verify the subscription status in `/subscription/status` and the payment, event, and subscription records in the local MongoDB database.

## Vercel Preview

- Set test/sandbox secrets with Vercel's **Preview** environment scope only.
- Set `FRONTEND_BASE_URL` to the exact Preview origin used for checkout return URLs.
- Register the matching Preview webhook URLs in provider test/sandbox mode.
- Configure `ADMIN_USERNAMES` for the intended Preview admin account if the admin subscription workspace is needed.
- Do not copy or modify the Production environment values while configuring Preview.

## Production configuration (not enabled by this change)

- Configure provider-approved live merchant accounts and live credentials in Vercel **Production** backend variables only after Preview checks pass.
- Set `PAYPAL_MODE=live`; use live Razorpay credentials and a live Razorpay webhook secret.
- Set `FRONTEND_BASE_URL=https://deutsch-lernen-ai.vercel.app` if that is the final production origin.
- Register the production URLs listed above in live mode. Confirm the exact canonical domain and subscribed events in each provider dashboard.
- Configure `ADMIN_USERNAMES`, MongoDB Atlas, and server-side secrets in the deployment environment. No production variables were changed as part of this implementation.
- Test a low-value live purchase only after the merchant account, website, refund policy, support contact, webhook deliveries, and settlement setup have been reviewed by the account owner.

The current code has not been tested against real provider credentials or provider-hosted sandbox checkout. Credentials, webhook delivery configuration, and end-to-end sandbox verification remain required before any launch claim.

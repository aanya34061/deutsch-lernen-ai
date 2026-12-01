# Subscription System

## Architecture

The app keeps its existing React/Vite + Bootstrap frontend, FastAPI backend, cookie-session authentication, and MongoDB collections. Premium uses a single non-recurring plan (`premium_90_days`). The backend is the only source of price, verified payment state, and entitlement.

India billing country (`IN`) selects Razorpay and exactly ₹99 INR. Other countries use PayPal and a local-currency amount calculated to equal $10 USD at the current Frankfurter reference rate. The backend maps the confirmed country to its current tender currency using Babel/CLDR currency data, rounds to that currency's minor-unit precision, and records the rate, rate date, source, and USD base amount with the quote and payment. Frankfurter rates are cached for up to six hours; checkout uses the same account-bound quote for ten minutes so the displayed and charged amount match. If the selected currency is not supported for PayPal checkout or no valid rate is available, pricing fails closed instead of substituting an invented amount. PayPal's supported currencies and region restrictions apply. Both prices grant 90 days. The frontend may suggest a country from the browser locale, but the user must confirm it; the server validates the code and chooses the provider and amount. This is a user-declared billing country, not an IP or residency verification service.

## Subscription lifecycle

1. An authenticated user confirms a billing country and requests a server-calculated price quote.
2. The server stores a short-lived, account-bound quote with server-calculated price and exchange-rate metadata.
3. The server creates a pending subscription and payment record from that quote; the frontend cannot submit an amount or currency.
4. The user pays using provider-hosted checkout.
5. Razorpay payment signature plus the provider's captured-payment record, or PayPal's server-side captured order, must confirm the expected order, currency, and amount.
6. A verified payment adds 90 days to the later of the current expiry and verification time. Repeating verification for the same provider payment does not add time twice.
7. Subscription access is active only while the user's access record is active, not revoked, and `expires_at` is later than current UTC time.
8. A refund event revokes current Premium access. Admin revocation does the same; a later verified purchase can grant access again.

No recurring billing or automatic charges are created. Notes, questions, and attempts remain stored after expiration. Manual grants and extensions are stored as subscription/audit records and never as payment revenue.

## Access control

`backend/app/services/subscription_service.py` contains the central `has_active_subscription(user_id)` check. The `/api/v1/study/*` router and `/api/v1/tutor/*` router require active access. The exercise detail and submission services also check material-generated exercises, preventing a Question Bank exercise from being reached through the general exercise API. Authenticated free lessons and other learning APIs retain their existing rules. Each note, conversation, and material query continues to scope records to the authenticated user.

Frontend locks are informational only. Backend routes return HTTP 403 with code `premium_required` for inactive accounts.

## MongoDB collections and indexes

- `subscriptions`: one record per purchase or audited manual grant/extension; contains user, plan, country, fixed amount/currency, provider, verified status, and UTC start/expiry timestamps.
- `subscription_access`: one per user; atomically tracks the effective expiry, applied grant identifiers, and revocation state.
- `price_quotes`: ten-minute user-scoped checkout quotes with selected billing country, local price, USD equivalent, FX rate/source/date, and TTL cleanup.
- `payments`: provider order/payment references, fixed amount, currency, status, verification time, and refund status. No card data is stored.
- `webhook_events`: provider event ID, event type, processing state, and timestamps. Failed events may be retried; successfully processed events are idempotent.
- `provider_refunds`: refund payment references received before their corresponding capture event, so out-of-order provider delivery cannot reactivate a refunded purchase.
- `subscription_audit`: admin ID, target user, action, reason, outcome, and timestamp for manual access changes.

Unique partial indexes prevent duplicate provider orders and payment IDs. Webhook provider/event ID pairs are unique. Existing collections and data are not removed. Required indexes are initialized idempotently by the existing database startup routine.

## API endpoints

Authenticated endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/subscription/pricing?country_code=IN` | Server-calculated country price and short-lived account-bound quote ID |
| GET | `/api/v1/subscription/status` | Current user's access and expiry |
| POST | `/api/v1/subscription/orders` | Create Razorpay or PayPal order from `{country_code, quote_id}`; amount and currency are read from the server's stored quote |
| POST | `/api/v1/subscription/razorpay/verify` | Verify Razorpay checkout signature and captured payment |
| POST | `/api/v1/subscription/paypal/capture` | Capture/check the current user's PayPal order |
| GET | `/api/v1/subscription/payments/{payment_id}` | Read own payment status |
| POST | `/api/v1/subscription/payments/{payment_id}/cancel` | Mark an unfinished checkout cancelled; cannot grant or remove paid access |

Provider webhook endpoints (provider signature verification replaces user-session authentication):

- `POST /api/v1/subscription/webhooks/razorpay`
- `POST /api/v1/subscription/webhooks/paypal`

Admin endpoints require a username in the server-only `ADMIN_USERNAMES` allowlist:

- `GET /api/v1/subscription/admin/overview`
- `GET /api/v1/subscription/admin/subscribers`
- `GET /api/v1/subscription/admin/subscribers/{user_id}`
- `GET /api/v1/subscription/admin/payments`
- `GET /api/v1/subscription/admin/reports?days=90`
- `POST /api/v1/subscription/admin/subscribers/{user_id}/grant`
- `POST /api/v1/subscription/admin/subscribers/{user_id}/extend`
- `POST /api/v1/subscription/admin/subscribers/{user_id}/revoke`

Revenue is reported separately by transaction currency; no misleading cross-currency total is produced. Converted purchase records retain their USD base amount and quoted FX rate/date for audit. Refund initiation is not exposed in this release; payment status changes only after a verified provider refund event.

## Current integration status

The provider adapters and webhook verifiers are implemented, but the repository has no Razorpay or PayPal credentials or registered webhook IDs. Checkout therefore fails closed until server-side credentials are configured. No sandbox/live provider payment has been verified and the implementation must not be described as live or production-ready until the setup steps, end-to-end sandbox checks, production credentials, and provider webhook registrations are completed.

# Admin Subscription Guide

## Access

The existing admin allowlist is reused. Add registered admin usernames to the backend-only `ADMIN_USERNAMES` setting (comma separated), then restart the backend. The app's existing `/admin` overview remains available and a **Subscription Management** navigation item opens `/admin/subscriptions`. The same username check protects every subscription-admin API.

## Dashboard and reports

The Overview tab shows registered users, distinct paying accounts, currently active and expired access, pending/failed/refunded payments, Razorpay and PayPal payment distribution, and a separate revenue total for each transaction currency. International checkout records also retain the $10 USD base value and the dated reference exchange rate used to price the selected local currency. Manual access grants do not count as purchases or revenue. Totals in different currencies are not combined.

The Reports tab shows verified daily/monthly payment records, provider/currency distribution, expiration dates, and an active-access trend based on stored purchase/grant intervals. Reports use UTC dates. A fully refunded purchase is excluded from revenue.

## Subscribers and access changes

Search users by account name, username, or email; filter by active, expired, revoked, pending, or free state; open Details to review subscription history, provider payment references, and admin audit events.

Admins can grant Premium, extend an existing subscription, or revoke access. Every action requires a reason and records the admin account ID, target user, action, period, outcome, and timestamp. Manual access does not create a payment, provider reference, or revenue. A later verified payment remains the only way to record paid revenue.

## Payments and refunds

The Payments tab filters by provider and state and shows provider order/payment IDs, amount, currency, verification state, and refund state. Refund initiation is not currently available in the app. Admins must process refunds through the payment provider dashboard; Premium access changes only after a valid Razorpay or PayPal refund webhook is verified.

Never mark a payment as captured or refunded by editing MongoDB manually. Do not store card numbers or security codes. If a provider event is in a failed processing state, check server logs for its sanitized failure class and let the provider retry after fixing the backend configuration.

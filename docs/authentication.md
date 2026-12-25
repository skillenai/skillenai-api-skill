# Access and account setup

Public catalog, full Open Data downloads, research, plan discovery and public content reads need no account. See [operation discovery](agent-operations.md) before requesting any credential.

## Sign in or enroll

The owner can [register](https://skillenai.com/register) or sign in, then verify their email. Use `getEnrollmentPlan` for `plus`, `pro` or `max`. Present the monthly price, included credits, renewal and overage terms, then share the returned Skillenai registration, sign-in or review URL. Only a verified organization administrator reviews the offer and completes Stripe Checkout. Never collect passwords, verification links, payment details or the private checkout link. Check [Billing](https://skillenai.com/dashboard/billing) for activation, cancellation and plan changes.

## Plugin and keys

Run `/skillenai:api setup`. Verify the Skillenai site and matching code in your own browser. Approve only an authorization you started. The device grant saves a long-lived read key in `~/.skillenai/.env` with mode 0600. It has no app grants by default. You can also create a named key in [API Keys](https://skillenai.com/dashboard/keys). Never paste it into chat or a command line. Use a secret manager to provide `SKILLENAI_API_KEY` to the SDK or the bundled `scripts/agent.py`.

The verified owner must select the correct key and enable each app permission, including prerequisites. Approve a spending limit separately. A subscription does not approve either. Revoke the key in API Keys to remove its access. Subscription changes remain separate.

## External app OAuth

Use [authorization metadata](https://skillenai.com/.well-known/oauth-authorization-server), [app resource metadata](https://skillenai.com/.well-known/oauth-protected-resource/api/backend) and a registered public client. Follow the [current authorization guide](https://skillenai.com/auth.md) with a trusted OAuth library, system browser, exact redirect URI, fresh state, PKCE S256 and issuer validation. Request only required scopes for `https://skillenai.com/api/backend`. Keep access tokens in memory. Authorize again on expiry. Revoke access under [Connections](https://skillenai.com/dashboard/connections).

Supply the short-lived app token to `Client(app_token=token)` or inject `SKILLENAI_APP_TOKEN` into a dedicated CLI process using `call --oauth`. No OAuth login or refresh takes place in the SDK. App tokens are never forwarded to Data Products or MCP. An app token cannot authorize key-only operations such as alerts or publication. Never substitute a browser session, device code or MCP token.

Use the [budget and recovery guide](agent-operations.md#budgets-and-recovery) for billing errors. Check credit and rate headers when available. Never trace a signed request or share credentials, authorization codes or private responses.

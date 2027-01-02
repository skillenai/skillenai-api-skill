# Access and account setup

Public catalog, full Open Data downloads, research, plan discovery and public content reads need no account. See [operation discovery](agent-operations.md) before requesting any credential.

## Sign in or enroll

The owner can [register](https://skillenai.com/register) or sign in, then verify their email. Use `getEnrollmentPlan` for `plus`, `pro` or `max`. Present the monthly price, included credits, renewal and overage terms, then share the returned Skillenai registration, sign-in or review URL. Only a verified organization administrator reviews the offer and completes Stripe Checkout. Never collect passwords, verification links, payment details or the private checkout link. Check [Billing](https://skillenai.com/dashboard/billing) for activation, cancellation and plan changes.

## Plugin and keys

Run `/skillenai:api setup`. Verify the Skillenai site and matching code in your own browser. Approve only an authorization you started. The device grant saves a long-lived API key in `~/.skillenai/.env` with mode 0600. You can also create a named key in [API Keys](https://skillenai.com/dashboard/keys). Never paste it into chat or a command line. Use a secret manager to provide `SKILLENAI_API_KEY` to the SDK or the plugin command `uv run --no-config --script scripts/agent.py`.

Keys can access private data and spend credits under your account permissions. Review each action before approving it. Revoke access in API Keys. If a previously restricted credential is declined, ask the owner to reconnect or issue a new key. Subscription changes remain separate.

## External app OAuth

Use [authorization metadata](https://skillenai.com/.well-known/oauth-authorization-server), [app resource metadata](https://skillenai.com/.well-known/oauth-protected-resource/api/backend) and a registered public client. Follow the [current authorization guide](https://skillenai.com/auth.md) with a trusted OAuth library, system browser, exact redirect URI, fresh state, PKCE S256 and issuer validation. Request `account` for `https://skillenai.com/api/backend`. Keep access tokens in memory. Rotate the refresh token through your OAuth client. If disconnected or idle for 30 days, reconnect with the owner’s approval. Revoke access under [Connections](https://skillenai.com/dashboard/connections).

Supply the short-lived app token to `Client(app_token=token)` or inject `SKILLENAI_APP_TOKEN` into a dedicated CLI process using `call --oauth`. No OAuth login or refresh takes place in the SDK. For content, only `listPosts` and `getPost` accept app OAuth. Use an API key for Markdown previews, uploads and changes to posts. App tokens are never forwarded to Data Products or MCP. Never substitute a browser session, device code or MCP token.

Use the [credit and recovery guide](agent-operations.md#credits-and-recovery) for billing errors. Check credit and rate headers when available. Never trace a signed request or share credentials, authorization codes or private responses.

## Remote MCP

Use `https://skillenai.com/mcp` with a remote MCP client. Public research and Open Data downloads are available without signing in. For account tools choose OAuth. Clients supporting Client ID Metadata Documents (CIMD) can identify themselves using a published HTTPS document. Verify the client and callback in your browser before approving. Never paste API keys into the server URL.

The client manages PKCE and rotating refresh tokens. Access tokens last one hour. A connection expires after 30 days of inactivity. Disconnect it in [Connections](https://skillenai.com/dashboard/connections) to end access and stop its schedules. Sign-in does not approve a purchase or a paid request.

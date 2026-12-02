# Limited Cloudflare Worker staging

This workflow is deliberately restricted to the existing activation Worker named
`dragon-ball-activation` and its existing D1 binding. It does not deploy to
production, query D1, create or alter licenses, modify routes, or change secrets.

Create an account-owned API token scoped to **Specified Workers**, select only
`dragon-ball-activation`, and assign the **Editor** role. Give the token a short
expiration date. Do not use Global API Key or account-wide Admin. The Worker
Editor role is sufficient to upload a version with existing resource bindings.
See https://developers.cloudflare.com/workers/authorization/workers/.

Store these values as GitHub Actions repository secrets, never in source:

- `CLOUDFLARE_API_TOKEN` (the limited token)
- `CLOUDFLARE_ACCOUNT_ID` (the account ID from the dashboard's Account Details)

Run **Check or Stage Activation Worker** on the release-kit branch with mode
`check` first. It verifies current production and latest versions, known D1
binding, required secret names and compatibility configuration. It does not
read secret values and does not make changes. If an inactive version already
exists or the config differs, it stops.

After the check passes, mode `stage` creates an inactive version through the
Cloudflare Versions Upload API. Strict inheritance preserves existing bindings
without retrieving or resupplying their values. The workflow confirms that
the earlier version is still the one serving 100 percent of traffic. It
never calls the deployment API. A subsequent production deployment requires
a separate decision and verification.

Revoking the token or removing its GitHub secret after the work is complete
prevents further use of that token. Leave the Worker runtime secrets and D1
binding alone.

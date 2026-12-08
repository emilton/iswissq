# Optional forwarding proxy

This ESM Worker forwards only allowlisted iSwissQ routes to a configured private origin. It is included as a portable reference, with no live hosting-account manifest or deployment IDs.

Runtime configuration:

- `STUDIO_PUBLIC_HOST`: the exact hostname serving this Worker.
- `STUDIO_ORIGIN`: the private HTTPS Tailscale Funnel origin and studio mount; configure as a secret.
- `STUDIO_GATEWAY_TOKEN`: a server-to-server credential; configure as a secret and verify it at the origin.

The existing worker intentionally accepts only HTTPS origins under `.ts.net`. It does not provision Tailscale, an origin gateway or a hosting account. Hosting-specific packaging must be supplied by the recipient. The synthetic test origin is not a working service.

The Worker holds no image-rendering key or studio password. It requires same-origin browser writes, forwards only iSwissQ cookies, strips caller identity/authorization headers and disables shared response caching. A shared studio password grants all its holders the same project and rendering permissions; the Worker does not add per-person accounts.

The same proxy can serve token-scoped public download pages. These pages contain only the prepared picture, Download and Back to project; studio return requires authentication.

```sh
node --test scripts/test-proxy.mjs
bash scripts/build.sh
node scripts/validate-artifact.mjs
```

The build emits `dist/server/index.js` and validation imports that exact ESM artifact. No account credentials or network calls are needed to build or test it.

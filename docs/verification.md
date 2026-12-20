# Verification log

Results for the open questions in [spec.md §15](spec.md#15-verification-list-open-technical-questions). Each entry records what was tested, how, the result, and any change it forces in the spec.

## V6 — Python MCP library (M0)

**Status:** resolved 2026-12-20. **Decision (owner): official `mcp` SDK.** The spec changes below are applied to spec.md §4.1, §5, §6, S3 and the decision log.

**Question.** Official `mcp` SDK or FastMCP? It must support streamable HTTP in stateless mode, RFC 9728 protected-resource metadata, a hook so we verify bearer JWTs ourselves, and `tools/list` filtered per caller (spec §5, §6, §7).

### Versions tested

| Library | Version | Released | Notes |
|---|---|---|---|
| `mcp` (modelcontextprotocol/python-sdk) | 2.4.0 | 2026-12-18 | v2 line since 2026-07-28 (protocol 2026-07-28); 1.x still patched |
| `fastmcp` (PrefectHQ/fastmcp) | 4.2.10 | 2026-12-15 | v4 since 2026-08-31; 3.x still patched. **Built on `mcp`** (`mcp>=2.3,<3`): it subclasses the SDK's `MCPServer` and reuses its auth middleware and metadata routes |

Python 3.13.

### Method

I tested installed code, not documentation. The web summaries of both projects were thin and contradicted each other on versions. I built one prototype per library with the same shape: a `whoami` player tool, a `list_users` admin tool, `/healthz`, and our own token verifier. Both prototypes ran against one test script (Starlette `TestClient`, no network):

- **Tokens.** RS256 JWTs were signed locally with a test key and verified against a static JWKS. The verifier is our own code using PyJWT (already a dependency of `mcp`). It accepts only the algorithm the key declares and checks `iss` exactly, `aud`, `exp`/`nbf` with 60 s leeway, and the `player-three-users` group.
- **Protocols.** Clients on `2025-06-18` (`initialize`, then calls with no session id) and on `2026-07-28` (sessionless; `_meta` envelope plus `Mcp-Method`/`Mcp-Name` headers).

### Results

Both libraries pass all 24 checks:

| Check | `mcp` 2.4.0 | FastMCP 4.2.10 |
|---|---|---|
| Stateless streamable HTTP (`stateless_http=True`): no `Mcp-Session-Id`, every call stands alone | ✅ | ✅ |
| `2026-07-28` sessionless requests (list, call, identity) | ✅ | ✅ |
| Unauthenticated `/mcp` → `401` with `WWW-Authenticate: Bearer resource_metadata="…"` | ✅ | ✅ |
| RFC 9728 document names the Authentik issuer in `authorization_servers` | ✅ | ✅ |
| Bring-your-own verifier hook | `TokenVerifier` protocol (`verify_token(token) -> AccessToken \| None`) | `TokenVerifier` subclass, wrapped in `RemoteAuthProvider` |
| S2 refusals → `401`: malformed, expired, `nbf` in the future, wrong key, `alg: none`, HS256, `http://` issuer, wrong `aud`, missing group | ✅ (all 9) | ✅ (all 9) |
| Per-caller `tools/list`: player sees `whoami` only, admin sees both | ✅ `MethodMiddleware.on_list_tools` | ✅ `AuthMiddleware` plus a tag check |
| Player calling an admin tool by name is refused | ✅ JSON-RPC error `Unknown tool: list_users`, the same as for a tool that doesn't exist | ✅ `isError: "Authorization failed for tool 'list_users': insufficient permissions"`, which confirms the tool exists |
| Handler reads the verified identity from context (`get_access_token()`), and the input schema has no identity field (S1) | ✅ | ✅ |
| Pydantic return type → `outputSchema` plus `structuredContent` | ✅ | ✅ |
| Unauthenticated custom route (`/healthz`) | ✅ `custom_route` | ✅ `custom_route` |
| Neither library logs the bearer token in its auth path (grep of the bearer middleware and auth modules) | ✅ | ✅ |

### What separates them

| | `mcp` | FastMCP |
|---|---|---|
| Install size (fresh venv) | 28 packages, 24 MB | 61 packages, 54 MB (includes all of `mcp`) |
| What we would use beyond the SDK | none | nothing that matters. Its extras are OAuth proxies, about 20 provider presets, and its own `JWTVerifier` (on `joserfc`). We don't use them: we verify tokens ourselves, and rule 13 forbids provider-specific code |
| Release churn | One major version since 2024 (v2, 2026-07-28) | Majors in 2025-04, 2026-02 and 2026-08; two lines maintained in parallel |
| Admin-tool refusal | Indistinguishable from an unknown tool | Confirms the tool exists |
| Stability caveat | `MethodMiddleware` is exported publicly but marked *provisional: may change in a 2.x minor release* | `AuthMiddleware` is stable in v4 |
| Advertised capabilities | `tools`, plus empty `prompts`/`resources` | Same, plus `logging` and `extensions` |

### Recommendation

**Use the official `mcp` SDK (2.x): `MCPServer`, a `TokenVerifier` of our own on PyJWT, `AuthSettings` for the metadata, and one `MethodMiddleware` for role filtering.**

- It does everything V6 asks. The two prototypes were the same size: about 60 lines each.
- FastMCP adds no capability we need. Its transport, auth middleware and RFC 9728 routes *are* the SDK's, so choosing it adds a second release train (and its major-version churn) on top of the same core.
- The S4 behavior is slightly better: a player can't tell a hidden admin tool from a missing one.
- One supply-chain surface instead of two, in line with the project's first-party-only stance.

**Risks and mitigations.** `MethodMiddleware` is provisional, so we pin `mcp` exactly in `uv.lock` and let Renovate bump it. The S4 tests (list and call) fail loudly if the hook changes. If the API is ever removed, the fallback is the low-level `Server(on_list_tools=…)` handler, which needs no middleware. Set `AuthSettings.validate_token_resource=False` explicitly: Authentik has no RFC 8707 resource indicators and our verifier checks `aud`, and the SDK's default flips to `True` in 3.0.

**If FastMCP is chosen instead**, nothing in M0 changes except the dependency. The difference shows up in M1's auth layer.

### Spec changes the spike surfaced (applied)

1. **Metadata URL (§5).** RFC 9728 §3.1 puts the metadata for resource `https://player-three.wearearobot.com/mcp` at `/.well-known/oauth-protected-resource/mcp`. Both libraries serve it there, point `WWW-Authenticate` at it, and return 404 for the bare `/.well-known/oauth-protected-resource` that §5 names. Proposal: change §5 to the path-suffixed URL. Add the bare path as an alias only if a client probes it in V1.
2. **Admin refusal is not an HTTP `403` (§5 check 6, §6).** `tools/call` travels inside a `200` JSON-RPC response, so a player calling an admin tool gets a JSON-RPC error ("unknown tool"), not HTTP `403`. HTTP `403` is possible only for transport-level `insufficient_scope`, which we don't use. Proposal: reword §5 and §6 to "refused as an unknown tool".
3. **The token lives in request context (S3).** Both libraries keep the raw bearer token in `AccessToken.token` in a contextvar. The S3 test must prove we never log or serialize an `AccessToken`, not only the `Authorization` header.
4. **Host checking.** The SDK's DNS-rebinding protection turns itself on for localhost binds. In the pod, set `TransportSecuritySettings(allowed_hosts=["player-three.wearearobot.com"])` rather than disabling it.

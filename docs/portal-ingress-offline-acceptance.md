# Portal / Ingress offline acceptance checklist

This checklist records procedures for Portal and Ingress acceptance. Every
checkbox is unexecuted. It is the documentation slice of
[issue #249](https://github.com/Project-Helianthus/helianthus-ha-addon/issues/249).
See [add-on #239](https://github.com/Project-Helianthus/helianthus-ha-addon/issues/239)
for first-start wrapper behavior and
[gateway #1099](https://github.com/Project-Helianthus/helianthus-gateway/issues/1099)
for acceptance on a running Home Assistant installation.

## Baseline

Recheck these sources against the candidate before executing the checklist:

| Source | Observed implementation / acceptance boundary |
| --- | --- |
| [Add-on metadata](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/helianthus/config.json) | Declares Ingress on the existing HTTP listener port with the entry `portal/` and an administrator-only panel ([issue #268](https://github.com/Project-Helianthus/helianthus-ha-addon/issues/268)). HTTP GraphQL and subscriptions have separate path options; MCP has its own path. Host networking and published ports are existing packaging, not proof of selective publication. |
| [Startup wrapper](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/helianthus/rootfs/etc/services.d/helianthus-gateway/run) | Wires GraphQL/subscription/MCP paths, the explicit `/portal` mount and persistent instance identity. With the shipped options, it passes an empty `-address` and logs that `adapter_direct_address` is missing. Set it in the Helianthus add-on's **Configuration** tab. |
| [Add-on README](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/helianthus/README.md) | Documents `/data/instance_guid` surviving restart/update when `/data` is preserved. No promise of durable Portal configuration or investigation sessions follows from that identity file. |
| [Smoke runbook](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/SMOKE_RUNBOOK.md) | Existing runtime smoke checks are separate from Ingress acceptance; do not run its install/start steps as part of this offline procedure. |
| [Gateway Ingress prefix handling](https://github.com/Project-Helianthus/helianthus-gateway/pull/1338) | The packaged gateway uses `X-Ingress-Path` for browser routes. Every Portal section works through the Home Assistant panel on the default HTTP port without a gateway option for Ingress. |

The completed PORTAL work covers generic trusted external authentication and
path-prefix embedding ([gateway #999](https://github.com/Project-Helianthus/helianthus-gateway/issues/999)),
standalone configuration and optional Home Assistant embedding
([gateway #1002](https://github.com/Project-Helianthus/helianthus-gateway/issues/1002)),
Portal configuration and passive observation/cache
([gateway #1000](https://github.com/Project-Helianthus/helianthus-gateway/issues/1000)),
and selective publication
([gateway #1001](https://github.com/Project-Helianthus/helianthus-gateway/issues/1001)).
The eeBUS participation and publication reference is
[eeBUS registry #137](https://github.com/Project-Helianthus/helianthus-eebusreg/issues/137).
The gateway build that supports opening the Portal with an empty adapter address
is tracked by [add-on #318](https://github.com/Project-Helianthus/helianthus-ha-addon/issues/318).

The add-on image builds its gateway with the profile that leaves out Matter
(`-tags nomatter`), so the add-on carries no Matter output surface; Matter ships
only with the standalone bridge.

## Gateway routing and trust checks

Use gateway implementation evidence for the routing and trust cases below.
The add-on's local URL oracle checks only the fixture expectations.

### Routing observations to collect

Use only a synthetic fixture prefix `P = /fixture-ingress` (no trailing slash).
The table names browser-visible paths; a fixture proxy strips `P` exactly once
before forwarding. Root means the gateway's unprefixed mount, not a second
Portal implementation. If the accepted owner contract chooses another mount,
record the mapping explicitly and apply it consistently to every row.

| Case | Root path | Prefixed path | Expected observation |
| --- | --- | --- | --- |
| Entry | `/portal`, `/portal/` | `P/portal`, `P/portal/` | Slash canonicalization preserves the prefix, query and same origin; no redirect escapes to the root mount. |
| HTML and assets | `/portal/`, `/portal/assets/app.js`, `/portal/assets/app.css` | `P/portal/`, `P/portal/assets/app.js`, `P/portal/assets/app.css` | HTML and every imported asset load with appropriate content type; no missing asset is silently returned as HTML. A warm-cache reload still works. |
| Bootstrap/API | `/portal/api/v1/bootstrap`, `/portal/api/v1/health` | `P/portal/api/v1/bootstrap`, `P/portal/api/v1/health` | Browser fetches and every enabled bootstrap endpoint resolve within the prefix; absolute bootstrap paths cannot bypass it. Disabled capabilities stay unavailable. |
| GraphQL | `/graphql` | `P/graphql` | A synthetic read yields the same admitted data and error envelope through both mounts; customized configured paths are also covered. |
| Websocket subscriptions | `/graphql/subscriptions` | `P/graphql/subscriptions` | The documented websocket negotiation and synthetic subscription deliver an event through the proxy; disconnect/reconnect works without polling being mistaken for websocket success. Repeat with customized subscription path. |
| Portal stream | `/portal/api/v1/stream` | `P/portal/api/v1/stream` | SSE remains `text/event-stream`, produces bounded synthetic events and cancels on disconnect; this is separate evidence from GraphQL websocket subscriptions. |
| Relative navigation | `/portal/` | `P/portal/` | Every enabled section, keyboard navigation, refresh and browser back/forward stay under the selected mount. Follow relative links, query strings and fragments; test direct reload of any supported deep link. Unsupported routes must follow the owner's documented error behavior. |

- [ ] Exercise clean and warm browser caches; inspect requests and redirects,
  not just the first rendered page. Include nested script imports and any
  configured endpoint returned by bootstrap. Record a root-path escape as FAIL.
- [ ] Compare MCP and GraphQL observations of the same synthetic state against
  their owner contracts; Ingress routing must not redefine payloads, native
  evidence or the existing eBUS MCP behavior. Namespaces remain pre-stable
  before 1.0; intentional changes require owner documentation and goldens.

### Trust and publication boundaries

- [ ] Obtain the accepted #999 trust contract first: which proxy peer is trusted,
  how identity is supplied and sanitized, and how direct/untrusted access is
  handled. If unspecified, mark BLOCKED; do not choose header names, roles,
  grants or anonymous access rules in this checklist.
- [ ] In an in-process fixture, send missing, forged and conflicting forwarded
  identity/prefix headers from an untrusted peer. They must not grant identity,
  change the trusted base path or widen access. Trusted proxy identity must
  come only through the configured boundary; arbitrary forwarded headers are
  not authentication. Assert the exact rejection/anonymous response only after
  the owner contract specifies it. Keep existing native-write and eeBUS guards.
- [ ] Test the trusted peer with admitted and rejected identities, and a direct
  backend request outside that boundary. Distinguish HA session admission from
  gateway authorization; an authenticated page is not authority for all actions.
- [ ] Against the #1001 publication matrix, independently inspect Portal,
  adapter proxy, GraphQL, MCP and eeBUS output surfaces. A Portal session
  must not automatically publish any of them. A withheld surface remains
  unreachable/unadvertised as specified by its owner, including direct paths;
  a hidden button is insufficient. Test selective choices independently.
- [ ] Verify synthetic partial last-known-good state retains source/provenance
  and stale/unavailable markers across failures. Unknown native facts remain
  Unknown; Proven/Hypothesis/Unknown evidence is separate from qualification.
  Do not infer qualification or write authority from visibility in Portal.
- [ ] On the add-on build, confirm that the Portal reports no Matter: no Matter
  section, capability, output binding, bootstrap endpoint or status entry, and
  no Matter flag in the gateway's `--help`. Any Matter report is a FAIL of the
  add-on candidate, not a withheld surface.

The gateway owner handoff also includes zero-device onboarding with optional
families/output bindings absent, saved configuration surviving a synthetic
store restart, fresh-store defaults, and fail-closed handling of corrupt saved
configuration. Instance identity persistence must be checked separately from
Portal settings, snapshots and sessions. The gateway owners must define recovery
behavior and register implementation tests in their own CI; this add-on document
adds no executable gateway acceptance or CI registration.

## Offline fixture procedure (no Home Assistant or devices)

Run from a standalone checkout. This executable URL oracle uses synthetic
relative paths and the standard library only; it opens no sockets. It checks
the checklist's fixture expectations, not the Portal implementation.

```bash
python3 - <<'PY'
from urllib.parse import urljoin
for prefix in ("", "/fixture-ingress"):
    base = prefix + "/portal/"
    for relative in ("assets/app.js", "assets/app.css", "api/v1/bootstrap",
                     "api/v1/health", "api/v1/stream", "?view=semantic", "#semantic"):
        result = urljoin(base, relative)
        assert result.startswith(base), (base, relative, result)
    graphql = prefix + "/graphql"
    subscription = prefix + "/graphql/subscriptions"
    assert subscription == graphql + "/subscriptions"
    if prefix:
        assert not urljoin(base, "/portal/api/v1/stream").startswith(prefix + "/")
print("PASS: synthetic URL oracle; implementation acceptance remains unexecuted")
PY
```

The remaining local validation is this repository's
[local gate](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/scripts/ci_local.sh), run from the checkout root:

```bash
./scripts/ci_local.sh
```

Record each command, exit status and sanitized observation. Both local checks
are runnable from this checkout alone; neither establishes gateway routing,
trust, browser streaming or persistence acceptance.

## Checks on a running Home Assistant

These steps are part of
[gateway #1099](https://github.com/Project-Helianthus/helianthus-gateway/issues/1099)
and use a separately approved test installation. Obtain explicit operator
confirmation at action time before any install, configuration write, restart or
other live mutation. Do not execute the existing runbook's deployment commands
under offline-checklist authority.

- [ ] Record the candidate image/version, Home Assistant baseline and accepted
  contracts in the private test record. Open the Portal through the Home
  Assistant panel on desktop, mobile and in the Companion app with an admitted
  session. Repeat the routing table with the actual runtime prefix kept private.
  Confirm JS/CSS, GraphQL websocket subscriptions and SSE through HA, including
  reconnect after the separately approved restart. No mixed-content or root-path
  escape should appear in browser observations.
- [ ] Test missing/expired HA session and direct/untrusted backend access against
  the accepted trust contract. Forwarded-header spoofing must not authenticate.
- [ ] Start with the shipped options and an empty adapter address. Open the
  Portal through the Home Assistant panel and confirm that the add-on log
  directs the operator to `adapter_direct_address` in the add-on configuration.
  Repeat the selective publication observations. Portal access must not
  silently enable adapter proxy, API or output sharing.
- [ ] With action-time confirmation, restart/update while preserving the add-on
  data, then compare saved configuration and instance identity privately.
  A fresh isolated installation must show documented onboarding defaults.
- [ ] Record PASS / FAIL / BLOCKED / UNVERIFIED per case with sanitized evidence.
  Publish only family-level synthetic observations: no credentials, identities,
  serials, network coordinates, private captures or capture times.

Record the integration evidence under gateway #1099. Native protocol
qualification and release or hardware acceptance follow their own gates.

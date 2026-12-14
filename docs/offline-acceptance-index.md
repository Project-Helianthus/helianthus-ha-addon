# Offline acceptance index

[`scripts/build_offline_acceptance_index.py`](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/scripts/build_offline_acceptance_index.py)
assembles a bounded index of supplied test results for one already supplied 0.7
candidate ([issue #273](https://github.com/Project-Helianthus/helianthus-ha-addon/issues/273)).
It is a partial INT-17 preparation slice in
[Project #2](https://github.com/orgs/Project-Helianthus/projects/2): it collects
evidence, it does not produce it. It runs no check, fetches nothing, and builds,
writes, deploys, releases or tags nothing. A complete index is neither a release,
a candidate disposition nor hardware qualification.

The index is complete when the candidate identity is valid and every required
software gate passes. Physical gates are recorded, not decisive: each physical
row keeps the status and reason that the operator evidence gives it, whether
`pass`, `fail` or `unverified`, and none of them decides completeness or the exit
code. Release review is a separate condition: it stays open until the operator's
own hardware session has recorded a passing, reviewed row for every physical
gate, and neither a complete index nor an exit `0` releases it. Physical evidence
never changes runtime qualification.

```bash
python3 scripts/build_offline_acceptance_index.py --package-root <worktree> \
  --metadata <candidate.json> [--results <manifest.json> ...] \
  [--operator-evidence <record.json> ...]
```

The index is printed as one `helianthus-offline-acceptance-index/1` JSON document.

| Exit | Meaning |
| --- | --- |
| `0` | Complete: the candidate identity is valid and every required software gate passes. Physical rows may be `unverified` or `fail`; they are recorded in `physical` and do not enter `blocking`. Release review is not released by this exit. |
| `1` | An input could not be used (unreadable, outside the worktree, inside `.git`, repeated, oversized or malformed, or a usage error), or the candidate metadata validator did not return `VALID`. |
| `2` | Incomplete: the identity is valid, but a required software gate failed or is unverified; each names its reason. |

The result fields are `evidence`, `software.status`, `physical.status` and
`blocking`. `evidence` is `complete` exactly when the exit is `0`. `software.status`
is `complete` when every software row passes. `physical.status` reports the same
overall result as `evidence`, the overall result being the candidate identity and
the software rows: it is `complete` on exit `0` also while physical rows are
`fail` or `unverified`, and `incomplete` when a software gate fails or an input
is unusable, also when every physical row passes. It is not a summary of the
physical rows. The physical rows are kept unchanged, each with its own status and
reason, and are the place to read the recorded hardware level. `blocking` lists
every input error and every software row reason, never a physical row reason.

## Inputs

Every input is an explicit file named on the command line. Each must resolve,
after following links, to a regular file inside `--package-root` and outside
`.git`, at most 1 MiB, named once (a hard link to an input counts as the same
input). At most 16 result manifests and 16 operator
evidence records are read. Through the candidate metadata validator, the
worktree's packaging files are read as well. Nothing else is consulted: no
environment variable, home-directory file, sibling checkout, glob, default path
or network lookup. The only directory listings are the exact-case lookups of
references into this repository, and they never leave the worktree.
Diagnostics name an input by its role and position, never by its path, and never
echo unknown keys or other free-form input text.

All documents are strict UTF-8 JSON as in the
[candidate metadata contract](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/docs/candidate-metadata-contract.md):
duplicate keys, unknown or missing fields, wrong types and unknown values make
the whole document unusable. IDs are opaque IDs under the same publication
rules. Manifests carry no paths, host or network details, serials, captures,
times, contributor identities or source coordinates.

### Candidate metadata

The metadata is validated by
[`scripts/check_candidate_metadata.py`](https://github.com/Project-Helianthus/helianthus-ha-addon/blob/main/scripts/check_candidate_metadata.py)
against the worktree, in public-only mode: the private verification receipt
stays outside the checkout, while this tool reads only worktree-local inputs.
The packaging checks, including the one canonical packaging shape, remain that
validator's; this tool reads no workflow or packaging file itself.

Only a `VALID` result establishes the candidate identity. Any other result
leaves the `candidate-metadata-public` row unverified (`PRIVATE_EVIDENCE_REQUIRED`,
`INPUT_UNAVAILABLE`) or failed (every other class), exits `1`, and joins no
result or evidence to the candidate. A claim the validator can verify only with
its private receipt is therefore not usable here: supply metadata whose claim the
validator accepts in public-only mode.

With `VALID`, the row passes only when the validator reports no unmet public
prerequisite other than an acceptance entry that is still `pending`, because
those acceptance decisions are what the indexed evidence feeds. An unrecognised
packaging shape, a preparatory kind, an unfrozen BOM, unavailable labels or
references, outputs that are not bound, exact-BOM equality that is not claimed
verified, or a rejected acceptance entry leaves the row unverified with the
validator's reason. The index relies on the validator's public checks only: it
cannot check the private record behind a `verified` or `bound` claim and makes no
claim about it.

### Test-result manifests

A `helianthus-offline-test-results/1` manifest reports software gate runs:

```json
{
  "format": "helianthus-offline-test-results/1",
  "bundle_id": "bundle-synthetic-example",
  "association_id": "association-synthetic-example",
  "results": [
    {"gate": "addon-local-gate", "artifact_id": "artifact-addon-example",
     "outcome": "pass", "omitted_checks": []}
  ]
}
```

`results` holds 1 to 64 entries. `gate` is one of the software gates below
except `candidate-metadata-public`; a physical gate is invalid here. `outcome` is
`pass`, `fail`, `timeout` or `not-run`. `omitted_checks` names each required
check the run skipped, such as a network-only step, as a short public name
(`[a-z0-9][a-z0-9._-]*`, at most 64 characters, no restricted data); the index
reports only their count.

### Operator evidence records

A `helianthus-operator-evidence/1` record reports physical gate results:

```json
{
  "format": "helianthus-operator-evidence/1",
  "bundle_id": "bundle-synthetic-example",
  "association_id": "association-synthetic-example",
  "environment": "live",
  "gates": [
    {"gate": "passive-smoke-p01", "independent_review": "satisfied",
     "evidence_ref": {"repository": "https://github.com/Project-Helianthus/helianthus-gateway",
                      "path": "docs/testing/synthetic-example-record.md"},
     "cases": [{"case": "passive-smoke-p01", "outcome": "pass"}]}
  ]
}
```

`environment` is `live` or `simulated`; fixture, replay and emulator runs are
`simulated`. Each gate appears at most once per record, with its own
`independent_review` (`satisfied` or `missing`), its own public per-row evidence
record reference (the candidate metadata public reference form; `null` when not
yet available) and cases drawn from that gate's case list, each at most once. A
case `outcome` is the owning procedure's per-case disposition: `pass`, `fail`,
`blocked` or `not-run`, or, for a reserved matrix cell only, its category
outcome `blocked-infra` or `planned` (see below). The owning gate's
classification decides it: a documented expected failure is `pass` only when
that classification accepts the case, and an unexpected failure, an unexpected
pass or an infrastructure block is `fail` or `blocked`, never `pass`. A category
outcome on any case other than a reserved cell of that category makes the record
malformed. Operator evidence is supplied only through
`--operator-evidence`; a record passed as a result manifest, or the reverse, is
malformed.

## Required gates

The software gates are fixed in the tool and the physical gates in its pinned
catalog copy. Rows are never taken from the inputs, so an omitted gate cannot
disappear; changing them needs a reviewed change to the tool, the copy and this
page. Software gates decide the result with the candidate identity; physical
gates are reported on every index and decide the separate release review.

| Software gate | Subject | Required result |
| --- | --- | --- |
| `candidate-metadata-public` | Candidate metadata | Computed by this tool as described above; never supplied. |
| `addon-local-gate` | `components.addon` | This repository's `./scripts/ci_local.sh` on the candidate add-on artifact. |
| `gateway-local-gate` | `components.gateway` | The gateway repository's required local gate on the candidate gateway artifact. |
| `explorer-offline-acceptance` | `components.explorer` | The [Explorer offline acceptance card](https://github.com/Project-Helianthus/helianthus-vrc-explorer/blob/main/docs/offline-acceptance.md) on the candidate Explorer artifact. |
| `ha-integration-local-gate` | `components.ha_integration` | The HA integration repository's required local gate on the candidate integration artifact. |

The physical gates come from the gateway's
[hardware-acceptance catalog](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/docs/testing/hardware-acceptance-catalog.md),
version 4, through its copy in this repository,
`scripts/fixtures/hardware-acceptance-catalog.json`. The tool pins the SHA-256 of
that copy and refuses to start when the copy is missing or its bytes do not
match the pin (exit `1`, one fixed line on standard error, no index). It reads
the copy beside the script once at start, never a network or sibling copy.
There is one physical gate per gate of the catalog's active form,
`adaptermux-v2`, in the catalog's order: the retained handoff rows, then the 173
matrix cells. The
[consolidated candidate hardware acceptance handoff](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/docs/testing/consolidated-candidate-handoff.md)
governs every case with its procedures, preconditions and stop conditions.
Every gate is a single-case gate whose one case is named after the gate, with its
own per-row record and review. The index names the catalog it applied in
`hardware_acceptance_catalog` (`version` and `form`).

One table in the tool maps each catalog row to its gate. The retained rows keep
their names:

| Physical gates | Catalog rows | Cases |
| --- | --- | --- |
| `passive-smoke-p01`, `passive-smoke-p02`, `passive-smoke-p06` | P01, P02, P06 | the gate's own ID |
| `esera-passive-boundary` | ESERA / FOLLOWUP-01 | the gate's own ID |
| `legacy-persist-p1` … `legacy-persist-p6`, `legacy-persist-n1` … `legacy-persist-n4` | LEGACY-PERSIST P1 … N4 | the gate's own ID |
| `legacy-identity-p1` … `legacy-identity-p6`, `legacy-identity-n1` … `legacy-identity-n5` | LEGACY-IDENTITY P1 … N5 | the gate's own ID |
| `legacy-mux` | LEGACY-MUX | the gate's own ID |
| `ha-ingress-routing`, `ha-ingress-trust`, `ha-ingress-lifecycle` | HA/Ingress routing, trust, lifecycle and identity | the gate's own ID |
| `explorer-pi` | Explorer Pi | the gate's own ID |
| `eebus-output-binding` | INT-12 eeBUS output binding | the gate's own ID |
| `huawei-smartlogger-identity`, `huawei-smartlogger-monitoring-publication`, `huawei-smartlogger-degraded-reconnect`, `huawei-smartlogger-negative-cross-family` | HUAWEI-SMARTLOGGER identity, monitoring publication, degraded and reconnect, negative cross-family | the gate's own ID |
| `huawei-emma-identity`, `huawei-emma-monitoring-publication`, `huawei-emma-degraded-reconnect`, `huawei-emma-negative-cross-family` | HUAWEI-EMMA identity, monitoring publication, degraded and reconnect, negative cross-family | the gate's own ID |
| `huawei-sdongle-identity`, `huawei-sdongle-monitoring-publication`, `huawei-sdongle-degraded-reconnect`, `huawei-sdongle-negative-cross-family` | HUAWEI-SDONGLE identity, monitoring publication, degraded and reconnect, negative cross-family | the gate's own ID |
| `adaptermux-<transport>-<invariant>`, from `adaptermux-ens-ad01` to `adaptermux-ebusd-es01` | each matrix cell, such as ENS-AD01 | the gate's own ID |

A matrix cell's gate is its transport and invariant in lower case, so ENS-AD01
is `adaptermux-ens-ad01`. The catalog's other output-binding row names an output
that the add-on build leaves out; the table maps it to no gate. A catalog row
that the table does not name, a retained row that is no longer in the active
form, or a gate name that repeats makes the copy unusable, so the tool refuses
to start. The gates of the retired form, its transport and proxy summaries, the
AD rows and P03 to P05, are not gates and have no alias: a record that names one
is malformed. The catalog's prior RTU applicability row is not a gate: it
records historical evidence that stays Not run for this candidate, with no
repeat session scheduled, and the index never turns it into a live result.

Reserved categories, in the catalog's precedence order `BI-02`, `PL-01`,
`PL-02`, `PL-03` and `PL-04`, name cells that are reported without being run.
The first of these categories that lists a cell decides it. A reserved cell
passes only with its own live, reviewed and recorded operator evidence whose
case outcome is that category's outcome: `blocked-infra` for `BI-02`, `planned`
for the others. Any other outcome of a reserved cell leaves it `unverified`,
except `fail`, which fails it. A passing reserved cell is an index result for
the supplied evidence; it is not physical acceptance of the behaviour the cell
names.

The twelve Huawei rows are the handoff's Modbus TCP rows for the gateway families
`huawei.smartlogger`, `huawei.emma` and `huawei.sdongle` of the
[multi-endpoint contract](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/977614c944cd685bef75b5b12148e1110ed7653a/api/modbus-multi-endpoint-runtime.md):
four per family, each a single-case gate with its own record and review. A family
summary cannot replace its four rows, and the evidence of one family or kind of
row never reaches another gate. The gateway registers every Huawei instance as
withheld until that family's own native contract admits a qualification, so these
rows stay `unverified` until the operator supplies reviewed live evidence for them.
A software result, simulated evidence or a record shared with another gate cannot
pass one. A pass is an index result for the supplied evidence, not a
qualification, an admission or a support claim.

### Refreshing the catalog copy

A new catalog version is adopted in one change to this repository: copy the
gateway's `docs/testing/hardware-acceptance-catalog-v1.json` byte for byte to
`scripts/fixtures/hardware-acceptance-catalog.json`, set the pinned SHA-256 in
the tool to the digest of those bytes, and update the gate table, the tests and
this page when rows are added, retired or renamed. Never edit the copy, and never
change the pin without the copy, or the copy without the pin.

## Joining and row results

Results are joined to the validated candidate by bundle, association and opaque
artifact identity. A manifest or record is current only when both its
`bundle_id` and `association_id` equal the candidate's.

A software row passes only when exactly one current result names the gate, that
result names the candidate's artifact for the row's subject, its outcome is
`pass` and it omitted no check. Otherwise the row is:

- `fail` when the single current result reports `fail`;
- `unverified` when the result timed out, was not run, omitted checks or names
  another artifact; when more than one current result names the gate; when only
  results for another association of the same bundle (stale) or for another
  bundle (a different BOM) exist; or when no result exists (missing).

A physical row is recorded with its own status and reason and never changes the
exit code. It passes only when exactly one current `live` record covers the
gate, its entry has `independent_review: satisfied` and a linked per-row
evidence record, and every case of the gate is `pass`. The record must be in a
Project-Helianthus repository; when it points into this repository it must
exist in the worktree and must not be one of the supplied inputs, also through a
hard link. With that one
live record, any failed case makes the row `fail`. Otherwise the row stays
`unverified`: no evidence, only simulated evidence, only stale or different-BOM
evidence, more than one live record, a missing review or record, or a case that
is blocked, not run or not accounted for. A record linked from more than one
gate leaves each of those gates `unverified`, also when the links reach the same
file under different spellings. Software results never reach physical rows.

The index is `complete` only when no input error occurred, the candidate
identity is valid and every software row passes; missing and stale software
results keep it `incomplete`. `software.status` follows the software rows, while the
overall result decides `physical.status`, so it is `complete` while a physical
row has not passed, including a failed row, which stays `fail` on its own row and
is never shown as a pass.
`blocking` lists every input error and every software row reason, and no
physical row reason. A reviewer reads the physical rows themselves for the
hardware level.
The index also carries the candidate's opaque IDs, the validator's exit code,
its public-only derived disposition and its own sanitized lines, never input
paths or values from manifests that do not match the candidate. A complete index
promotes no disposition: the candidate stays `not-ready` until the validator,
with its private receipt, derives more.

## Limits

`pass`, `fail` and `unverified` are index results for the supplied evidence,
not evidence grades: the evidence vocabulary remains `Proven`, `Hypothesis`,
`Unknown`, and qualification and admission stay separate decisions under their
owning contracts. The index authenticates no manifest or record, reads no record
outside this repository and reproduces no run; it trusts its explicit inputs
only as far as these rules allow. Live results stay with the consolidated
operator session and its separately authorized procedures; nothing here
authorizes a device action, an installation write or a release. A complete index
with unrun or failing physical rows leaves release review open; only reviewed
passing rows from that session close it, and they are never read as
qualification. Any candidate
change creates a new association under the candidate metadata contract, which
makes every earlier result stale here.

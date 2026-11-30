# Security Policy

## Supported Versions

MetaDatarr receives security fixes for the latest released version and the
`main` branch. Older releases may not receive fixes. Upgrade to the latest
release before reporting an issue.

| Version | Supported |
| --- | --- |
| Latest release | Yes |
| `main` branch | Yes |
| Older releases | No |

## Reporting a Vulnerability

Report vulnerabilities privately through GitHub's private vulnerability
reporting for this repository. Open the repository **Security** tab and use
the **Report a vulnerability** button when available.

Do not open a public issue with vulnerability details, proof-of-concept code,
or exploit steps.

If private reporting is unavailable, open a minimal GitHub issue asking
maintainers for a private contact channel. Include no vulnerability details in
that issue; maintainers will follow up privately.

## Dependency Audit Gate

Run the dependency audit gate from the repository root:

```
npm audit --prefix code/frontend --audit-level=high
pip-audit -r code/backend/requirements.txt
pip-audit -r code/backend/requirements-dev.txt
npm run test:dependency-audit
```

`npm run test:dependency-audit` runs all three scanners and is part of `npm test`.
High or critical advisories block unless reviewed as dev-only and excluded from the
shipped image. Low and medium advisories are non-blocking unless reachable in the
shipped image. Missing tools, offline scanners, or unreadable results fail the gate.

Accepted dev-only exceptions: `GHSA-68fv-2mgg-jv7q` (source-map-js),
`GHSA-587h-7wmj-h5pm` (vite), `GHSA-5gmw-xhrv-c9v3` and
`GHSA-85c8-ppgw-ccpr` (tinypool), `GHSA-5xrq-8626-4rwp` (vitest). Reviewed
low/medium non-blocking advisories: `GHSA-67mh-4wv8-2f99`,
`GHSA-rj75-hqrm-r3gf`, `GHSA-4w7w-66w2-5vf9`, `GHSA-v6wh-96g9-6wx3`,
`GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-9jrq-w75r-8gcw`,
`GHSA-rq7h-c2jc-7f22`, `GHSA-fx2h-pf6j-xcff`. Re-review each exception when
dependencies or image contents change.

## Response Expectations

Maintainers aim to acknowledge reports within 5 business days. Reports are
triaged and reporters receive status updates as triage progresses. Disclosure
is coordinated with the reporter after a fix or mitigation is available.

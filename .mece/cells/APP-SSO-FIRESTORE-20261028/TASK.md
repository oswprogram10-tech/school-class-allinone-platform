# B21/B22 production SSO and Firestore readiness

## Human-approved decisions

- Implement the local source and synthetic verification before any deployment.
- Use ThinkGrow OIDC Authorization Code Flow with PKCE S256; preserve existing Origin checks.
- Change only the cloud ThinkGrow `__session` cookie to `SameSite=Lax`; keep local/emulator behavior Strict.
- Deploy B21 and B22 as separate Cloud Run services using generated HTTPS `run.app` origins.
- Use separate named Firestore databases in Seoul: `b21-school-operations` and `b22-transition-support` (`asia-northeast3`).
- Do not create cloud resources, change live data, deploy, publish, commit, or push in this cell.

## Scope

Implement a first-party OIDC provider on ThinkGrow's existing same-origin `/api/oidc/*` route, secure OIDC relying-party sign-in and app-owned server sessions in B21/B22, and production Firestore adapters for both apps. Configure both apps to fail closed when the required environment, Secret Manager values, or ADC are absent. Keep all service URLs, secrets, database IDs, and role claims server-side; do not change unrelated features or files.

## Security / architecture requirements

- Register only the OIDC Authorization Code grant; require state, nonce, PKCE S256, exact redirect URI, exact client, short-lived single-use codes, server-to-server token exchange, issuer/audience/signature/nonce validation, host-only HttpOnly app session cookies, and no access token in browser storage or URLs.
- Resolve user claims only from the existing ThinkGrow identity session; include only `sub`, `name`, `role`, and verified `school_id` when available. Do not infer grade, guardian links, school liaison designation, or new permissions.
- B21 accepts active school-admin identity and teacher identity subject to its existing grant policy. B22 maps only ThinkGrow `teacher` to app `staff` and `student` to `student`; never map `school_admin` to `school_liaison`.
- B21 and B22 must use distinct named Firestore databases and Cloud Run service identities; never use the default ThinkGrow database. Resolve app databases only by explicit configured IDs and fail closed otherwise.
- Use synthetic tests / in-memory Firestore fakes. Do not contact live Firebase/GCP or read production user data.

## Verification and report

Run the two apps' documented unit suites and relevant cloud identity tests only. Check syntax and whitespace. Record changed paths, test results, environment values still required, and deployment/resource-creation blockers in `REPORT.md`. Commit no changes.

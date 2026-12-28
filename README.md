# AssetIQ — IT Asset Inventory, Warranty & Lifecycle

<p><img src="static/logo.svg" alt="AssetIQ logo" width="96" height="96"></p>

© 2026 Faris Ali Javed. All rights reserved.

AssetIQ tracks company IT assets (tag, type, model, owner, location), calculates
warranty expiry and lifecycle age, and scores replacement risk 0–100 using
age, warranty, condition, assignment, encryption and patching — so refresh
budgets go to the highest-risk devices first. Includes a chatbot that never
asks for passwords.

## Features
- Separate sign-up / sign-in / forgot-password pages; already-registered guard
- Asset inventory sorted highest-risk first; In service / In repair / Retired
- AI-style risk score, warranty end date, lifecycle %, risks & recommendations
- Duplicate asset-tag guard; assets visible only to creator or IT admin/agent
- Notifications, admin-only audit trail, aggregate-only public stats
- Brevo email updates to the registered creator (demo addresses skipped)
- Privacy page at `/privacy` (linked from nav, sign-up and footer): what is
  stored, who can see it, cookies, email, retention
- Privacy/security: PBKDF2 passwords, hashed reset codes, HttpOnly SameSite
  cookies, CSP/security headers, no personal data or secrets in code

## Demo accounts (labelled demo data)
- Demo user: demo@assetiq.app / DemoUser2026!
- Demo IT admin: admin@assetiq.app / DemoAdmin2026!

## Run
`python app.py` (stdlib only). Env: `ADMIN_EMAILS`, `BREVO_API_KEY`,
`BREVO_SENDER_EMAIL`, `SECURE_COOKIES=1`, `PORT`.

## Honest limits
Simulated inventory — no live Intune/SCCM/MDM tenant connection. Free Render
SQLite data can reset on redeploy/restart.

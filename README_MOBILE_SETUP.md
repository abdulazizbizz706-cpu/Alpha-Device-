# OutreachOS AI — S2S Mobile Cloud

This edition is designed to run in the cloud so the user can use it from an Android phone without keeping a PC on.

## What it contains
- Mobile-first web app / PWA install flow
- Password-protected dashboard
- Groq AI copilot (server-side API key)
- PostgreSQL cloud database
- CSV lead import and duplicate checks (email, phone, MC/DOT)
- Lead list, basic report and activity log
- No email sending. No spam-filter evasion. No delivery guarantees.

## One-time setup (can be completed from Android)
You need a hosting account and a PostgreSQL database. This ZIP is source code; it is not already hosted at a public URL.

### A. Create cloud database
1. Open https://neon.tech/ in mobile Chrome and create a free PostgreSQL project (if a free plan is offered in your region).
2. Open its connection details and copy the PostgreSQL connection string. Keep it private.
3. If the provider gives `postgres://`, change the prefix to `postgresql://` if needed; retain `sslmode=require`.

### B. Deploy the website
1. Open https://github.com/ in Chrome, create a private repository, and upload the extracted project files. Do NOT upload `.env` or any API key.
2. Open https://render.com/ and sign up. Choose New > Blueprint (or Web Service if Blueprint is unavailable), connect the private repository.
3. Render reads `render.yaml`. Add environment variables:
   - `GROQ_API_KEY`: paste a newly rotated key from Groq Console
   - `DATABASE_URL`: paste the Neon PostgreSQL connection string
   - `ADMIN_PASSWORD`: choose a long unique login password
4. Deploy. Wait for the service to become Live. Open its HTTPS `onrender.com` URL on your phone.
5. Log in using the password you set. The first startup creates the tables automatically.

### C. Install on Android
1. Open the deployed HTTPS website in Chrome.
2. Tap the three dots > Install app / Add to Home screen.
3. Launch OutreachOS from the new home-screen icon.

## Important
- Revoke any Groq key exposed in chat and create a fresh one. Never share the new key.
- Free hosting services may sleep, restart, have usage limits, or change plan terms. A sleeping service may take time to wake.
- Keep the GitHub repository private. Never commit `.env`.
- Use a unique password. Add MFA to hosting/GitHub accounts.
- Before production use, add password reset, stronger user management, audit controls, rate limiting, backups and data retention settings.
- Email sending is intentionally not implemented. Add it only through a compliant provider with consent/legal review, opt-out and suppression workflows. Do not use personal Gmail for unsolicited bulk outreach.

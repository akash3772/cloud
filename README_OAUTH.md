OAuth (Google & Facebook) — Setup

This project includes optional Google and Facebook sign-in using Authlib.
The server includes guarded routes and template wiring so social buttons only appear when the provider credentials are present.

What you must provide (local or production):
- GOOGLE_CLIENT_ID
- GOOGLE_CLIENT_SECRET
- FACEBOOK_CLIENT_ID
- FACEBOOK_CLIENT_SECRET

Local development
1. Create a `.env` file at the project root (or add these to your environment):

   GOOGLE_CLIENT_ID=your-google-client-id
   GOOGLE_CLIENT_SECRET=your-google-client-secret
   FACEBOOK_CLIENT_ID=your-facebook-client-id
   FACEBOOK_CLIENT_SECRET=your-facebook-client-secret

2. Install Python dependencies (Authlib is already listed in `requirements.txt`):

```powershell
python -m pip install -r requirements.txt
```

3. Run the app locally:

```powershell
python app.py
```

4. Visit `/login` — the Google and Facebook buttons will appear if the corresponding env vars are present. Clicking them will start OAuth flows.

Production (Fly / Render / other)
- Add the four variables above as secrets on your hosting provider.
  - Fly example: `flyctl secrets set GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... FACEBOOK_CLIENT_ID=... FACEBOOK_CLIENT_SECRET=...`
  - Render: set environment variables in the service dashboard.

Notes & troubleshooting
- Make sure your OAuth redirect URLs are configured in the provider console to point to your app's callback endpoints:
  - Google callback: https://<your-domain>/auth/google
  - Facebook callback: https://<your-domain>/auth/facebook

- Google uses OpenID Connect discovery — make sure your client is a web application client and the redirect URI matches exactly.
- Facebook requires that the app requests `email` permission; if Facebook does not return an email, the login will fail.
- If `authlib` is not installed or the client id/secret are not set, the server will not show social login buttons and the `/login/google` and `/login/facebook` routes will redirect back to `/login` with an explanatory flash message.

Security
- Never commit client secrets to source control. Store them as platform secrets or environment variables.

If you want, I can:
- Add a small admin page that lists which providers are enabled (debug page).
- Add automated tests that validate the login button appears when env vars are set (requires running a test server).

# Relay landing site

Static Arabic (`index.html`, the default home page) and English (`en/index.html`)
pages, hosted on Vercel; `ar/index.html` only redirects old links to `/`. Download
buttons show the newest app version from the latest GitHub release
(free `*.vercel.app` address). They were first generated from the Design canvas with
`build_site.py`; they are now edited directly (download link, share tags), so don't
regenerate them over these edits.

- Share previews: `og.png` (English) and `og-ar.png` (Arabic), 1200x630.
- Icons: `favicon.svg`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`.
- Download button: the current `relay-releases` APK and its SHA-256.
- Shop sign-up: the "Request access" buttons open a popup form that posts to
  `/api/v1/signup-requests` on this site; `vercel.json` passes that one path to
  the Relay server, so requests land in Platform → Sign-up requests.

# SEO indexation: release gate
The Pages workflow deliberately constructs `robots.txt` with `Disallow: /` and the strict public-artifact allowlist excludes sitemap.xml. This patch does not change those controls. Both public pages now carry explicit noindex,nofollow; restricted account, accounting, command-center and operations shells retain existing noindex,nofollow. This is intentionally conservative pending an explicit indexing release decision.

Check the local build:

```sh
python3 scripts/seo-preview.py --root _site
python3 scripts/seo-preview.py --root _site --preview-dir seo-preview-local --acknowledge-local-preview-only
```

The preview is NOT a complete website or authorized deployment. It produces only two public HTML metadata previews, a candidate sitemap and candidate robots file. Canonical URLs use the official GitHub Pages origin and project path, not local staging. Private pages, user profiles, personalized results, query strings, internal JSON and operational telemetry are not listed. No guessed lastmod/changefreq values.

Before a future authorized indexing release: confirm indexing intent, owner review and legal/data scope; remove noindex only from the public pair in the real generated artifact, integrate the sitemap into the exact manifest allowlist and test it, explicitly revise robots policy without treating robots as authentication. GitHub project Pages robots in a subpath are not authoritative for an entire origin; confirm applicable origin root robots at release. Verify public canonical/sitemap endpoints and private noindex/auth/RLS independently; index only selected public URLs, not staging. No Search Console submissions or external actions from this preview. Current release controls and all cost/security guards remain in force.

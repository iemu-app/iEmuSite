# iEmuSite

Source of the iEmu websites: `iemu.app` and each project's own site, such as
`idroid.iemu.app`.

## Layout

```text
shared/     layout, stylesheet and images every site uses
sites/      one folder per site: site.toml, templates/, content/<language>.toml, assets/
scripts/    build.py and deploy.py
dist/       the built tree (ignored)
```

A site's `output` in its `site.toml` is its folder in the built tree: `""` for
the root site (`iemu.app`), `iDroid` for `idroid.iemu.app`. The built tree is
published as the repository `iemu-app.github.io`, so `iemu.app/iDroid/` and
`idroid.iemu.app/` serve the same files.

## The one rule

A built page uses relative URLs only, and a site never reaches outside its own
folder; the build copies `shared/assets` into each site. That is what lets the
same files work at a domain root and below a path. Templates write local URLs
as `{{ root }}assets/…`; a link to another site comes from `site_link()`, and
an address that must be absolute (canonical, `hreflang`, Open Graph) comes
from the site's `url`. `build.py` fails when a page breaks the rule.

## Build and publish

```sh
pip install -r requirements.txt
scripts/build.py              # build dist/ and check it
scripts/deploy.py             # build, then sync and commit into ../iemu-app.github.io
scripts/deploy.py --push      # the same, and push
```

To look at a build, serve `dist/` for the root layout and `dist/iDroid/` for
the subdomain layout:

```sh
python3 -m http.server 8000 --directory dist
python3 -m http.server 8001 --directory dist/iDroid
```

## Adding a language or a site

A language is an entry in `LANGUAGES` of `scripts/build.py`, its code in a
site's `languages`, and a `content/<code>.toml` with the same keys as the
others; a missing key fails the build. A site is a new folder under `sites/`
with its own `site.toml`.

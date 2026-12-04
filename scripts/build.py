#!/usr/bin/env python3
"""Build every site of iemu.app into dist/.

dist/ has the layout of the published tree: a site's `output` in its
site.toml is its folder there ("" for the root site, "iDroid" for idroid).

Every site is self-contained and its pages use relative URLs only, so the same
files work at a domain root (idroid.iemu.app/) and below a path
(iemu.app/iDroid/). The build ends with a check of that rule: no URL starts
with "/", every relative URL names a file that exists, and none climbs out of
its own site's folder. A URL that must be absolute (canonical, hreflang, Open
Graph) is built from the site's `url`.

    build.py            build all sites and check them
    build.py --check    check an existing dist/ without rebuilding
"""

import argparse
import re
import shutil
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup, escape

ROOT = Path(__file__).resolve().parent.parent
SITES = ROOT / "sites"
SHARED = ROOT / "shared"
DIST = ROOT / "dist"

# A language's pages live in `dir` below the site root; the default language
# of a site lives at the site root itself.
LANGUAGES = {
    "en": {"code": "en", "html": "en", "label": "English", "dir": "en"},
    "zh-hant": {"code": "zh-hant", "html": "zh-Hant", "label": "繁體中文", "dir": "zh-hant"},
}

URL_ATTRIBUTES = {"href", "src", "poster", "data", "action"}
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
INLINE_LINK = re.compile(r"\[([^\]]+)\]\(([a-z0-9-]+)\)")
INLINE_CODE = re.compile(r"`([^`]+)`")


def load_sites():
    sites = {}
    for config in sorted(SITES.glob("*/site.toml")):
        site = tomllib.loads(config.read_text(encoding="utf-8"))
        site["name"] = config.parent.name
        site["source"] = config.parent
        site["output"] = site["output"].strip("/")
        if not site["url"].endswith("/"):
            sys.exit(f"{config}: url must end with /")
        sites[site["name"]] = site
    return sites


def language_dir(site, code):
    return "" if code == site["default_language"] else LANGUAGES[code]["dir"]


def page_folder(site, code, page):
    """The page's folder below its site root, as a tuple of parts."""
    return tuple(p for p in (language_dir(site, code), *page["path"].strip("/").split("/")) if p)


def inline(links):
    """Text with [label](link-name) and `code`, escaped, as markup."""
    def render(text):
        html = str(escape(text))
        def anchor(match):
            return f'<a href="{escape(links[match.group(2)])}">{match.group(1)}</a>'
        html = INLINE_LINK.sub(anchor, html)
        return Markup(INLINE_CODE.sub(r"<code>\1</code>", html))
    return render


def build_site(site, sites):
    out = DIST / site["output"]
    for assets in (SHARED / "assets", site["source"] / "assets"):
        if assets.is_dir():
            shutil.copytree(assets, out / "assets", dirs_exist_ok=True)

    env = Environment(
        loader=FileSystemLoader([site["source"] / "templates", SHARED / "templates"]),
        autoescape=select_autoescape(["html"]), undefined=StrictUndefined,
        trim_blocks=True, lstrip_blocks=True)
    env.filters["inline"] = inline(site.get("links", {}))

    for code in site["languages"]:
        language = LANGUAGES[code]
        content = tomllib.loads(
            (site["source"] / "content" / f"{code}.toml").read_text(encoding="utf-8"))
        for page in site["pages"]:
            folder = page_folder(site, code, page)
            root = "../" * len(folder)

            def absolute(other_code, site=site, page=page):
                parts = page_folder(site, other_code, page)
                return site["url"] + "".join(f"{p}/" for p in parts)

            def site_link(name, site=site, code=code, root=root):
                """A link to another site: down into a nested one, else its own address."""
                other = sites[name]
                lang = language_dir(other, code) if code in other["languages"] else ""
                tail = f"{lang}/" if lang else ""
                if site["output"] == "" and other["output"]:
                    return f"{root}{other['output']}/{tail}"
                return other["url"] + tail

            alternates = [{
                **LANGUAGES[other],
                "relative": root + "".join(f"{p}/" for p in page_folder(site, other, page)) or "./",
                "absolute": absolute(other),
                "current": other == code,
            } for other in site["languages"]]

            html = env.get_template(page["template"]).render(
                t=content, site=site, lang=language, root=root, canonical=absolute(code),
                default_absolute=absolute(site["default_language"]),
                alternates=alternates, site_link=site_link, links=site.get("links", {}))
            target = out.joinpath(*folder) / "index.html"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(html, encoding="utf-8")


class Urls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if not value:
                continue
            if name in URL_ATTRIBUTES:
                self.found.append(value)
            elif name == "srcset":
                self.found += [part.split()[0] for part in value.split(",") if part.strip()]


def check_url(url, file, site_root, problems):
    if url.startswith("#") or SCHEME.match(url):
        return
    where = file.relative_to(DIST)
    if url.startswith("/"):
        problems.append(f"{where}: {url} starts with / and breaks below a path")
        return
    path = url.split("#")[0].split("?")[0]
    target = (file.parent / path).resolve()
    if site_root != target and site_root not in target.parents:
        problems.append(f"{where}: {url} leaves the site's own folder")
    elif not (target.is_file() or (target / "index.html").is_file()):
        problems.append(f"{where}: {url} names nothing in dist/")


def check(sites):
    problems = []
    roots = sorted((DIST / s["output"] for s in sites.values()),
                   key=lambda p: len(p.parts), reverse=True)
    for file in sorted(DIST.rglob("*")):
        if file.suffix not in (".html", ".css"):
            continue
        site_root = next(r for r in roots if r == file.parent or r in file.parents).resolve()
        text = file.read_text(encoding="utf-8")
        if file.suffix == ".html":
            parser = Urls()
            parser.feed(text)
            urls = parser.found
        else:
            urls = [u.strip("'\" ") for u in re.findall(r"url\(([^)]+)\)", text)]
        for url in urls:
            check_url(url, file, site_root, problems)
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="check an existing dist/ without rebuilding")
    args = parser.parse_args()
    sites = load_sites()
    if not args.check:
        if DIST.exists():
            shutil.rmtree(DIST)
        for site in sites.values():
            build_site(site, sites)
    problems = check(sites)
    for problem in problems:
        print(f"build.py: {problem}", file=sys.stderr)
    if problems:
        sys.exit(1)
    pages = sum(1 for _ in DIST.rglob("index.html"))
    print(f"dist/: {len(sites)} sites, {pages} pages, relative URLs verified")


if __name__ == "__main__":
    main()

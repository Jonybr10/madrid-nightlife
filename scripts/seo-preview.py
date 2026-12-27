#!/usr/bin/env python3
"""Offline metadata/sitemap preview. Deliberately never changes the Pages artifact."""
import argparse
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = "https://jonybr10.github.io/madrid-nightlife/"
PUBLIC = {"index.html": BASE, "music-intelligence.html": BASE+"music-intelligence.html"}
PRIVATE = ("account.html", "accounting.html", "command-center.html", "operations.html")
LOCKED_META = '<meta name="robots" content="noindex,nofollow">'
PUBLIC_META = '<meta name="robots" content="index,follow">'
NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"

class Metadata(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.titles = []
        self.description = []
        self.canonicals = []
        self.robots = []
        self.in_title = False
        self.feed(path.read_text(encoding="utf-8"))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
            self.titles.append("")
        elif tag == "meta":
            for k, target in (("description", self.description), ("robots", self.robots)):
                if a.get("name", "").lower() == k:
                    target.append(a.get("content", ""))
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href", ""))
    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
    def handle_data(self, data):
        if self.in_title:
            self.titles[-1] += data

def verify_locked(root):
    titles, descriptions = set(), set()
    for name, url in PUBLIC.items():
        meta = Metadata(root/name)
        assert meta.canonicals == [url], name
        assert meta.robots == ["noindex,nofollow"], name
        assert len(meta.titles) == len(meta.description) == 1, name
        assert 10 <= len(meta.titles[0].strip()) <= 80 and 30 <= len(meta.description[0]) <= 200, name
        titles.add(meta.titles[0]); descriptions.add(meta.description[0])
    assert len(titles) == len(descriptions) == len(PUBLIC)
    for name in PRIVATE:
        meta = Metadata(root/name)
        assert meta.robots == ["noindex,nofollow"], name
        assert not meta.canonicals, name
    assert (root/"robots.txt").read_text() == "User-agent: *\nDisallow: /\n"
    assert not (root/"sitemap.xml").exists()

def create_preview(root, dest):
    root, dest = root.resolve(), dest.resolve()
    # Must be distinct and new; never write inside the guarded build.
    if dest.exists() or dest == root or root in dest.parents:
        raise ValueError("Destination must be new and outside the guarded artifact")
    verify_locked(root)
    dest.mkdir(mode=0o700)
    ET.register_namespace("", NAMESPACE)
    sitemap = ET.Element("{"+NAMESPACE+"}urlset")
    for name, canonical in PUBLIC.items():
        original = (root/name).read_text(encoding="utf-8")
        assert original.count(LOCKED_META) == 1
        (dest/name).write_text(original.replace(LOCKED_META, PUBLIC_META), encoding="utf-8")
        item = ET.SubElement(sitemap, "{"+NAMESPACE+"}url")
        ET.SubElement(item, "{"+NAMESPACE+"}loc").text = canonical
    ET.ElementTree(sitemap).write(dest/"sitemap.xml", encoding="utf-8", xml_declaration=True)
    (dest/"robots.txt").write_text("User-agent: *\nDisallow: /madrid-nightlife/account.html\nDisallow: /madrid-nightlife/accounting.html\nDisallow: /madrid-nightlife/command-center.html\nDisallow: /madrid-nightlife/operations.html\nSitemap: "+BASE+"sitemap.xml\n", encoding="utf-8")
    (dest/"PREVIEW-NOT-FOR-DEPLOY.txt").write_text("Metadata-only preview. Not a complete build. Production indexability requires explicit approval, economic and security release gates, sitemap allowlist change, build validation, and confirmation of origin-level robots.txt.\n")
    verify_preview(root,dest)

def verify_preview(root,dest):
    got = [n.text for n in ET.parse(dest/"sitemap.xml").findall(".//{"+NAMESPACE+"}loc")]
    assert got == list(PUBLIC.values()) and len(set(got)) == len(PUBLIC)
    assert not any((dest/n).exists() for n in PRIVATE)
    for name, url in PUBLIC.items():
        meta = Metadata(dest/name)
        assert meta.canonicals == [url] and meta.robots == ["index,follow"], name
        assert (root/name).is_file()
    for name in PRIVATE:
        assert "/madrid-nightlife/"+name in (dest/"robots.txt").read_text()
    assert "Sitemap: "+BASE+"sitemap.xml" in (dest/"robots.txt").read_text()
    verify_locked(root)

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--preview-dir", type=Path)
    p.add_argument("--acknowledge-local-preview-only", action="store_true")
    args=p.parse_args()
    verify_locked(args.root)
    if args.preview_dir:
        if not args.acknowledge_local_preview_only:
            p.error("local preview requires explicit acknowledgement")
        create_preview(args.root,args.preview_dir)
        print("PASS local preview: 2 public routes; 4 private routes excluded; original artifact locked")
    else:
        print("PASS locked artifact: 2 public metadata pages + 4 private noindex pages")

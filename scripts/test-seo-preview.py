#!/usr/bin/env python3
"""Offline synthetic SEO safety tests against a minimal HTML fixture."""
from pathlib import Path
import tempfile
import runpy
import subprocess
import sys
import xml.etree.ElementTree as ET
module=runpy.run_path(str(Path(__file__).with_name("seo-preview.py")))
PUBLIC,PRIVATE=module["PUBLIC"],module["PRIVATE"]
verify,preview,verify_preview=module["verify_locked"],module["create_preview"],module["verify_preview"]
def rejects(fn):
    try:
        fn()
    except (ValueError, AssertionError):
        return
    raise AssertionError("incorrectly accepted unsafe state")
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/"locked";root.mkdir()
    for i,(name,url) in enumerate(PUBLIC.items()):
        (root/name).write_text(f'<title>Public test page {i}</title><meta name="description" content="Traceable nightlife information for public test {i}"><meta name="robots" content="noindex,nofollow"><link rel="canonical" href="{url}">')
    for name in PRIVATE:
        (root/name).write_text('<meta name="robots" content="noindex,nofollow">')
    (root/"robots.txt").write_text("User-agent: *\nDisallow: /\n")
    verify(root)
    dest=Path(tmp)/"preview";preview(root,dest);verify_preview(root,dest)
    rejects(lambda:preview(root,root/"nested"))
    rejects(lambda:preview(root,dest))
    proc=subprocess.run([sys.executable,str(Path(__file__).with_name("seo-preview.py")),"--root",str(root),"--preview-dir",str(Path(tmp)/"notack")],capture_output=True)
    assert proc.returncode!=0 and not (Path(tmp)/"notack").exists()
    p=root/"account.html";old=p.read_text();p.write_text('<meta name="robots" content="index,follow">');rejects(lambda:verify(root));p.write_text(old)
    p=root/"index.html";old=p.read_text();p.write_text(old.replace(PUBLIC["index.html"],"http://localhost:3000/"));rejects(lambda:verify(root));p.write_text(old)
    p=root/"index.html";p.write_text(old.replace("noindex,nofollow","index,follow"));rejects(lambda:verify(root));p.write_text(old)
    (root/"sitemap.xml").write_text("premature");rejects(lambda:verify(root));(root/"sitemap.xml").unlink()
    p=dest/"sitemap.xml";old=p.read_text();xml=ET.parse(p);ns=module["NAMESPACE"];ET.SubElement(ET.SubElement(xml.getroot(),"{"+ns+"}url"),"{"+ns+"}loc").text=PUBLIC["index.html"]+"account.html";xml.write(p);rejects(lambda:verify_preview(root,dest));p.write_text(old)
    verify_preview(root,dest)
print("PASS SEO preview: 10 local positive/negative scenarios")

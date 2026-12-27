#!/usr/bin/env python3
"""Verify local official Supabase browser bundle and notices before Pages packaging."""
import argparse, base64, hashlib, json, pathlib, re
repo=pathlib.Path(__file__).resolve().parents[1]
manifest=json.loads((repo/"vendor/manifest.json").read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def verify(root):
    root=pathlib.Path(root)
    sdk=root/"supabase-sdk-2.89.0.js"
    notices=root/"supabase-sdk-2.89.0-LICENSE.txt"
    lock=repo/"vendor/package-lock.json"
    assert sha(sdk)==manifest["sha256"]
    assert sha(notices)==manifest["licenseSHA256"]
    assert sha(lock)==manifest["lockSHA256"]
    locked=json.loads(lock.read_text())["packages"]
    assert locked["node_modules/@supabase/supabase-js"]["version"]=="2.89.0"
    assert locked["node_modules/@supabase/supabase-js"]["integrity"]==manifest["npmIntegrity"]
    assert all(v.get("integrity","").startswith("sha512-") and v.get("resolved","").startswith("https://registry.npmjs.org/") for k,v in locked.items() if k)
    actual="sha384-"+base64.b64encode(hashlib.sha384(sdk.read_bytes()).digest()).decode()
    assert actual==manifest["sri"]
    for route in ["account.html","command-center.html"]:
        html=(root/route).read_text()
        assert html.count('src="supabase-sdk-2.89.0.js" integrity="'+actual+'"')==1
        assert "script-src 'self';" in html and "https://cdn.jsdelivr.net" not in html
    for route in ["identity.js","command-center.js"]:
        assert "https://cdn.jsdelivr.net" not in (root/route).read_text()
    print("Vendor SDK, lock, SHA256, SRI, license, local HTML policy PASS")
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",default=str(repo))
    a=ap.parse_args();verify(a.root)

#!/usr/bin/env python3
"""Fail closed before creating or uploading the public Pages tarball."""
import argparse, base64, json, pathlib, re, sys, tempfile
ROOT_FILES = """.nojekyll aaa-context.css aaa-context.js account.html accounting.html agenda.json command-center-config.js command-center.css command-center.html command-center.js identity-config.js identity.js index.html music-intelligence.html operations-build.json operations-recovery.js operations.html private-transport.js public-catalog.js robots.txt worldwide.js supabase-sdk-2.89.0.js supabase-sdk-2.89.0-LICENSE.txt""".split()
CATALOG = """artist-identity-crosswalk artist-links artist-research-index artist-research-leads artist-research-progress artist-research-queue hype-recovery impact-schedule index intelligence-gaps master-recovery-report music-intelligence music-research-queue radar-queue recovery-cycle-003-ledger recovery-cycle-003 recovery-cycle-004 recovery-cycle-005 recovery-cycle recovery-ledger source-candidates world-events""".split()
DICE = "artists candidate-links geography manifest review venues".split()
ALLOWED = frozenset(ROOT_FILES + ["catalog/"+n+".json" for n in CATALOG] + ["catalog/dice/"+n+".json" for n in DICE])
PATTERNS = {
"supabase_secret": rb"sb_secret_[A-Za-z0-9_-]{20,}",
"openai_secret":rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}",
"github_token":rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})",
"google_api_key":rb"AIza[A-Za-z0-9_-]{35}",
"private_key":rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
"database_password_uri":rb"postgres(?:ql)?://[^\s:/]+:[^\s@]+@"
}
def check(root):
    root=pathlib.Path(root)
    if root.is_symlink() or not root.is_dir():return ["invalid_root"]
    findings=[]; seen=set();total=0
    for p in root.rglob("*"):
        rel=p.relative_to(root).as_posix()
        if p.is_symlink():findings.append("symlink");continue
        if p.is_dir():
            if rel not in ("catalog","catalog/dice"):findings.append("directory_not_allowlisted")
            continue
        if not p.is_file():findings.append("nonregular_file");continue
        if rel not in ALLOWED:findings.append("file_not_allowlisted");continue
        seen.add(rel);size=p.stat().st_size;total+=size
        if size>=20_000_000:findings.append("file_size");continue
        data=p.read_bytes()
        for kind,pattern in PATTERNS.items():
            if re.search(pattern,data):findings.append(kind)
        for token in re.finditer(rb"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",data):
            try:
                payload=token.group().split(b".")[1]
                claims=json.loads(base64.urlsafe_b64decode(payload+b"="*((-len(payload))%4)))
                if claims.get("role")!="anon":findings.append("nonanon_jwt")
            except Exception:findings.append("unclassified_jwt")
    if seen!=ALLOWED:findings.append("required_file_absent")
    if total>=20_000_000:findings.append("artifact_size")
    return sorted(set(findings))
def self_test():
    with tempfile.TemporaryDirectory() as d:
        r=pathlib.Path(d)
        for n in ALLOWED:
            p=r/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("fixture")
        assert check(r)==[]
        p=r/"catalog/dice/private.json";p.write_text("synthetic");assert "file_not_allowlisted" in check(r);p.unlink()
        p=r/"index.html";p.write_text("sb_secret_"+"X"*32);assert "supabase_secret" in check(r);p.unlink()
        p.symlink_to(r/"agenda.json");assert "symlink" in check(r);p.unlink()
        assert "required_file_absent" in check(r)
        p.write_text("fixture");(r/"agenda.json").write_bytes(b" "*20_000_000);assert "artifact_size" in check(r)
    print("6 local synthetic public-artifact cases passed")
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--root");ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:self_test()
    elif a.root:
        f=check(a.root)
        if f:print("Artifact blocked: "+", ".join(f),file=sys.stderr);sys.exit(1)
        print(f"Artifact passes exact allowlist ({len(ALLOWED)} files), type and credential-pattern checks")
    else:ap.error("provide --root or --self-test")

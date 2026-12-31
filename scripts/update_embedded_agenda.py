"""Rebuild only the exact inline window.AGENDA payload. Escape script-breakout characters."""
import argparse,json,pathlib
MARKER='<script>window.AGENDA='
END=';</script>'
def embed(html,data):
    if not isinstance(html,str) or not isinstance(data,dict):raise ValueError("Invalid HTML or agenda")
    if html.count(MARKER)!=1 or html.count("window.AGENDA=")!=1:raise ValueError("Missing or ambiguous AGENDA marker")
    a=html.index(MARKER)+len(MARKER); b=html.find(END,a)
    if b<0:raise ValueError("Missing exact AGENDA terminator")
    try:
        if not isinstance(json.loads(html[a:b]),dict):raise ValueError("Invalid previous embedded AGENDA")
    except (ValueError,TypeError) as exc:raise ValueError("Invalid previous embedded AGENDA") from exc
    payload=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    for old,new in (("<","\\u003c"),(">","\\u003e"),("&","\\u0026"),("\u2028","\\u2028"),("\u2029","\\u2029")):
        payload=payload.replace(old,new)
    if json.loads(payload)!=data:raise ValueError("Agenda roundtrip mismatch")
    return html[:a]+payload+html[b:]
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default=".");p.add_argument("--check",action="store_true");a=p.parse_args()
    root=pathlib.Path(a.root);path=root/"index.html";html=path.read_text();data=json.loads((root/"agenda.json").read_text());result=embed(html,data)
    if a.check:
        if html!=result:raise SystemExit("ERROR: Embedded AGENDA is not the canonical safe payload")
    elif html!=result:path.write_text(result)
    print("Embedded AGENDA canonical and exact, "+str(len(data.get("events",[])))+" Madrid events; regenerate CSP if modified.")

#!/usr/bin/env python3
"""Read-only inspection of every public artifact file, with honest candidate/unknown boundaries."""
import argparse, collections, hashlib, json, pathlib, re, urllib.parse
from html.parser import HTMLParser
from quarantine_dice_venues import explicit
P=re.compile(r'\b(?:demo|sample|test|testing|prueba|pruebas|fake|mock|mockup|example|fixture|lorem|ipsum|placeholder|tbd|dummy|simulado|ficticio|ficticia|synthetic|syntético|sintético|sintetico)\b|(?:example\.(?:com|org|net|invalid)|localhost|127\.0\.0\.1)',re.I)
URL=re.compile(r'(?:https?://|javascript:|data:)[^\s\"\x27<>]+',re.I)
TEXT_FIXTURE=re.compile(r'\b(?:demo|sample|test venue|fake|mockup|fixture|lorem ipsum|ficticio|synthetic|sintético|tbd)\b',re.I)
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
class Page(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.stack=[];self.visible=[];self.hidden=[];self.controls=[];self.anchors=[]
 def handle_starttag(self,tag,attrs):
  x=dict(attrs);hidden=any(a[1] for a in self.stack) or 'hidden' in x or x.get('type')=='hidden';script=tag in ('script','style') or any(a[2] for a in self.stack)
  if tag in ('button','input','select','textarea','summary','form'):self.controls.append({'tag':tag,'id':x.get('id'),'hiddenByMarkup':hidden,'disabled':('disabled' in x),'placeholder':x.get('placeholder')})
  if tag=='a':self.anchors.append({'href':x.get('href'),'hiddenByMarkup':hidden})
  if tag not in VOID:self.stack.append((tag,hidden,script))
 def handle_startendtag(self,tag,attrs):self.handle_starttag(tag,attrs);self.handle_endtag(tag)
 def handle_endtag(self,tag):
  for i in range(len(self.stack)-1,-1,-1):
   if self.stack[i][0]==tag:del self.stack[i:];break
 def handle_data(self,data):
  if self.stack and self.stack[-1][2]:return
  if data.strip() and P.search(data): (self.hidden if self.stack and self.stack[-1][1] else self.visible).append(data.strip()[:250])

def walk(x,path=()):
 if isinstance(x,dict):
  for k,v in x.items():yield from walk(v,(*path,k))
 elif isinstance(x,list):
  for i,v in enumerate(x):yield from walk(v,(*path,i))
 elif isinstance(x,str):yield path,x

def marker_category(rel,path,value):
 if rel in ('catalog/dice/venues.json','catalog/dice/artists.json') and len(path)==3 and path[0]=='rows' and path[-1]==3:
  return 'explicit_OCR_venue_placeholder' if rel.endswith('venues.json') and explicit(value) else 'ambiguous_literal_OCR_candidate_not_verified'
 if (rel.startswith('catalog/recovery-') or rel=='catalog/master-recovery-report.json') and path[0]=='tests':return 'historical_QA_description_not_record'
 if rel=='catalog/source-candidates.json':return 'source_discovery_description_not_record'
 if rel=='catalog/world-events.json' and path[0]=='coverageQueue':return 'research_sampling_or_quarantine_metadata_not_record'
 if 'publicationQuarantine' in path:return 'OCR_quarantine_metadata_not_record'
 if re.search(r'\b(?:prueba|pruebas)\b',value,re.I):return 'documentary_proof_or_limit_explanation'
 return 'review_text_not_identity_marker'

def audit(root):
 root=root.resolve();files=[p for p in sorted(root.rglob('*')) if p.is_file()];checks={};metadata={};json_markers=[];url_findings=[];pages={};docs={};url_count=0;string_count=0
 for f in files:
  rel=f.relative_to(root).as_posix();raw=f.read_bytes();metadata[rel]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
  if f.suffix=='.json':
   d=json.loads(raw);docs[rel]=d
   for path,v in walk(d):
    string_count+=1
    if P.search(v):json_markers.append({'file':rel,'path':'/'.join(map(str,path)),'classification':marker_category(rel,path,v),'text':v[:250]})
    for u in URL.findall(v):
     url_count+=1
     try:q=urllib.parse.urlsplit(u);h=(q.hostname or '').lower()
     except ValueError:q=None;h=''
     if not q or q.scheme!='https' or not h or h in ('localhost','example.com','example.org','example.net','127.0.0.1') or h.endswith(('.example','.invalid','.local','.test')):url_findings.append({'file':rel,'path':'/'.join(map(str,path)),'url':u[:140]})
  elif f.suffix=='.html':
   parser=Page();parser.feed(raw.decode());pages[rel]={'visibleTextMarkerContexts':parser.visible,'hiddenTextMarkerContexts':parser.hidden,'controls':parser.controls,'anchorCount':len(parser.anchors)}
  elif f.suffix in ('.js','.css','.txt'):
   # Vendor/script lexical tokens such as RegExp.test are code, never classify as records.
   metadata[rel]['lexicalMarkerMatches']=len(P.findall(raw.decode(errors='replace')))
 m=docs['agenda.json'];w=docs['catalog/world-events.json'];events=m['events']+w['events'];venues=m['venues']+w['venues'];dice=docs['catalog/dice/venues.json'];checks['51_public_files_no_test_fixture_assets']=len(files)==51 and all(not re.search(r'(^|/)(?:test[-_]|fixture|scripts/|docs/)',r,re.I) for r in metadata);checks['all_JSON_urls_https_not_reserved']=not url_findings
 bad_names=[]
 for name,d in [('agenda.json',m),('catalog/world-events.json',w)]:
  for section in ['events','venues','artists','promoters','series','labels','radar','creators']:
   for e in d.get(section,[]):
    x=e.get('title') or e.get('name') or ''
    if explicit(x) or re.fullmatch(r'(?i)(?:demo|sample|dummy|lorem ipsum|synthetic|fake)(?:\s+(?:event|venue|artist|person|record|data))?',x):bad_names.append((name,section,e.get('id'),x))
 checks['canonical_identity_no_explicit_test_or_demo_name']=not bad_names
 checks['staged_OCR_venue_rows_no_explicit_test_TBD']=not any(explicit(r[3]) for r in dice['rows'])
 q=dice.get('publicationQuarantine',{});checks['staged_OCR_count_and_metadata_reconcile']=q.get('excludedRowsPublished') is False and q.get('publishedCandidateRowCount')==len(dice['rows']) and len(dice['rows'])+q.get('excludedRowCount',-1)==q.get('rawRowCount')
 # A deliberately unknown secret location is not a fake venue or map pin.
 unknown=[{'id':v['id'],'name':v['name'],'activeStatus':v.get('activeStatus'),'lat':v.get('lat'),'lon':v.get('lon')} for v in venues if v.get('isPlaceholder')];checks['unknown_location_placeholder_explicit_not_geocoded']=all(x['lat'] is None and x['lon'] is None and 'No es un local físico' in (x['activeStatus'] or '') for x in unknown)
 identity=(root/'identity-config.js').read_text();checks['public_identity_and_synthetic_login_disabled']=bool(re.search(r'\benabled\s*:\s*false\b',identity) and re.search(r'\btestPasswordEnabled\s*:\s*false\b',identity));fixture=[c for c in pages['account.html']['controls'] if c.get('id')=='fixtureLogin'];checks['staging_login_form_hidden_in_public_markup']=len(fixture)==1 and fixture[0]['hiddenByMarkup']
 checks['no_visible_static_demo_sample_placeholder_claim']=not any(TEXT_FIXTURE.search(x) for page in pages.values() for x in page['visibleTextMarkerContexts'])
 index=(root/'index.html').read_text();marker='<script>window.AGENDA=';start=index.index(marker)+len(marker);checks['embedded_fallback_exact']=json.loads(index[start:index.index(';</script>',start)])==m
 # Count, don't invent or silently erase valid zeros. Source truth and freshness are separate evidence tasks.
 metric_counts={k:{'missing':sum(e.get(k) is None for e in events),'zero':sum(e.get(k)==0 for e in events)} for k in ['sold','remaining','capacity','attendance','interested','price','hype','hypeCoverage']};price_zero=[{'id':e['id'],'basis':e.get('priceBasis') or e.get('priceType') or e.get('priceSource'),'sourcePresent':bool(e.get('source'))} for e in events if e.get('price')==0]
 checks['zero_price_distinguished_from_unknown_and_sourced_basis']=all(x['basis'] and x['sourcePresent'] for x in price_zero)
 return {'scope':'Static exact public artifact contents and explicit test/demo marker classification; no external source verification, no claim every unmarked record is true. Runtime control evidence separate. Unknown fields, editorial neutral HYPE, raw OCR candidate metadata and historic QA notes are not fake assertions.', 'checks':checks,'files':metadata,'jsonFiles':len(docs),'jsonStringsScanned':string_count,'jsonUrlsScanned':url_count,'urlFindings':url_findings,'jsonMarkerContexts':json_markers,'jsonMarkerClasses':dict(collections.Counter(x['classification'] for x in json_markers)),'canonicalNamesFlagged':bad_names,'pages':pages,'dataCounts':{'events':len(events),'venues':len(venues),'ocrVenueCandidates':len(dice['rows'])},'unknownLocations':unknown,'metricCounts':metric_counts,'zeroPriceBasis':price_zero}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=pathlib.Path);p.add_argument('--output',required=True,type=pathlib.Path);a=p.parse_args();d=audit(a.root);a.output.write_text(json.dumps(d,ensure_ascii=False,indent=2));passed=sum(d['checks'].values());print(json.dumps({'passed':passed,'total':len(d['checks']),'files':len(d['files']),'jsonFiles':d['jsonFiles'],'strings':d['jsonStringsScanned'],'urls':d['jsonUrlsScanned'],'markerClasses':d['jsonMarkerClasses'],'failed':[k for k,v in d['checks'].items() if not v]},ensure_ascii=False));raise SystemExit(0 if all(d['checks'].values()) else 1)

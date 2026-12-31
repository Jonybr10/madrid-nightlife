#!/usr/bin/env python3
"""Read-only, offline regression of generated public Pages artifact.
No browser, backend access, uploads, credentials, or deployment."""
import argparse, base64, collections, datetime, functools, hashlib, http.server, json, pathlib, re, threading
import urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda p:json.loads(p.read_bytes())
def valid_https(value):
    if not isinstance(value,str):return False
    q=urllib.parse.urlsplit(value)
    return q.scheme=='https' and bool(q.hostname) and q.username is None and q.password is None

class LocalRefs(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.targets=[]
    def handle_starttag(self,tag,attrs):
        at=dict(attrs)
        keys={'a':('href',),'script':('src',),'link':('href',),'img':('src',),'iframe':('src',),'source':('src',)}
        for key in keys.get(tag,()):
            v=at.get(key)
            if v:self.targets.append((tag,v))

def audit(root, expected_sha=None):
    root=root.resolve()
    m=load(root/'agenda.json');w=load(root/'catalog/world-events.json');g=load(root/'catalog/artist-links.json')
    gaps=load(root/'catalog/intelligence-gaps.json');build=load(root/'operations-build.json')
    e=m['events']+w['events'];ids=[x['id'] for x in e];evset=set(ids)
    vm={v['id'] for v in m['venues']};vw={v['id']:v for v in w['venues']};artists={x['id'] for x in g['artists']}
    checks={}
    def test(name, ok):checks[name]=bool(ok)
    test('revision',expected_sha is None or build['sha']==expected_sha)
    index=(root/'index.html').read_text(encoding='utf-8')
    marker='<script>window.AGENDA='
    try:
        start=index.index(marker)+len(marker); stop=index.index(';</script>',start)
        embedded_exact=index.count(marker)==1 and index.count('window.AGENDA=')==1 and json.loads(index[start:stop])==m
    except (ValueError,TypeError):embedded_exact=False
    test('embedded_agenda_exact',embedded_exact)
    # Independent byte-based hash verification, not the hash writer's output.
    scripts=list(re.finditer(r'<script\b([^>]*)>([\s\S]*?)</script\s*>',index,re.I))
    inline=[];external_ok=True
    for part in scripts:
        attrs=part[1]
        if re.search(r'\bsrc\s*=',attrs,re.I):
            src=re.search(r'\bsrc\s*=\s*["\']([^"\']+)["\']',attrs,re.I)
            if not src or re.match(r'^(?:[a-z][a-z0-9+.-]*:|//)',src[1],re.I):external_ok=False
        else:inline.append("'sha256-"+base64.b64encode(hashlib.sha256(part[2].encode()).digest()).decode()+"'")
    policy="script-src 'self' "+" ".join(inline)+"; script-src-attr 'none'; frame-src https://open.spotify.com https://www.youtube-nocookie.com; object-src 'none'; base-uri 'none'"
    metas=re.findall(r'<meta\b[^>]*http-equiv=["\']Content-Security-Policy["\'][^>]*content="([^"]*)"[^>]*>',index,re.I)
    test('index_inline_csp_exact',bool(inline) and external_ok and metas==[policy])

    test('dates_parse',all(datetime.date.fromisoformat(x['date']) for x in e))
    test('unique_global_event_ids',len(ids)==len(evset))
    test('unique_madrid_venues',len(vm)==len(m['venues']))
    test('unique_world_venues',len(vw)==len(w['venues']))
    test('madrid_venue_references',all(x['venue'] in vm for x in m['events']))
    test('world_venue_city_country_references',all(x['venueId'] in vw and (x['country'],x['city'])==(vw[x['venueId']]['country'],vw[x['venueId']]['city']) for x in w['events']))
    test('world_end_dates_not_before_start',all(not x.get('endDate') or datetime.date.fromisoformat(x['endDate'])>=datetime.date.fromisoformat(x['date']) for x in w['events']))
    test('all_event_sources_https',all(valid_https(x.get('source')) for x in e))
    gids=[x['id'] for x in g['events']]
    test('graph_events_exact',len(gids)==len(set(gids)) and set(gids)==evset)
    test('graph_unique_artist_profile_ids',len(artists)==len(g['artists']))
    rows=g['artistEvents']
    test('graph_link_events_exist',all(r['eventId'] in evset for r in rows))
    test('graph_link_profile_if_present',all(r.get('artistId') is None or r['artistId'] in artists for r in rows))
    rows_counter=collections.Counter(json.dumps(x,sort_keys=True,ensure_ascii=False) for x in rows)
    event_counter=collections.Counter(json.dumps(x,sort_keys=True,ensure_ascii=False) for v in g['byEvent'].values() for x in v)
    test('graph_event_index_exact',rows_counter==event_counter and all(x['eventId']==k for k,v in g['byEvent'].items() for x in v))
    by_artist={}
    for r in rows:
        a=r.get('artistId')
        if a:by_artist.setdefault(a,set()).add(r['eventId'])
    crosswalk=load(root/'catalog/artist-identity-crosswalk.json')['groups']
    alias_expected=[{'canonicalId':x['canonicalId'],'profileIds':x['ids']} for x in crosswalk if x['status']=='verified_same_identity' and len(x['evidence'])>=2 and x['canonicalId'] in x['ids'] and set(x['ids'])<=artists and len(x['ids'])>1]
    normal=lambda xs:{(x['canonicalId'],frozenset(x['profileIds'])) for x in xs}
    test('graph_alias_groups_evidence_exact',len(crosswalk)==len(alias_expected) and normal(alias_expected)==normal(g['identityGroups']))
    # Verified same-identity groups extend index entries, not artistEvents performance rows.
    alias_index_entries=0
    for group in alias_expected:
        members=group['profileIds'];union=set().union(*(by_artist.get(a,set()) for a in members))
        for a in members:
            alias_index_entries+=len(union-by_artist.get(a,set()))
        for a in members:by_artist[a]=set(union)
    test('graph_artist_index_exact_with_verified_aliases',{k:v for k,v in by_artist.items() if v}=={k:set(v) for k,v in g['byArtist'].items() if v})
    test('graph_alias_index_count_exact',alias_index_entries==g['stats']['aliasIndexEntries'])
    test('graph_profile_event_ids_exist',all(set(x.get('eventIds',[]))<=evset for x in g['artists']))
    test('graph_declared_counts',g['stats']['events']==len(e) and g['stats']['profiles']==len(artists) and g['stats']['relationships']==len(rows))
    # The public research index is generated from the same exact graph inputs, not copied from a stale snapshot.
    ri=load(root/'catalog/artist-research-index.json')
    ri_rows=ri['rows']; ri_members=[a for r in ri_rows for a in r['profileIds']]
    groups_by_canonical={x['canonicalId']:set(x['profileIds']) for x in alias_expected}
    test('research_index_all_profile_ids_exact',ri['profileIds']==len(artists) and set(ri['byArtist'])==artists and len(ri_members)==len(artists) and set(ri_members)==artists)
    test('research_index_canonical_groups_exact',ri['identityGroups']==len(ri_rows)==len(artists)-sum(len(x['profileIds'])-1 for x in alias_expected) and len({r['id'] for r in ri_rows})==len(ri_rows) and all(set(r['profileIds'])==groups_by_canonical.get(r['id'],{r['id']}) for r in ri_rows))
    test('research_index_event_edges_exact',ri['byArtist']==g['byArtist'] and all(r['eventIds']==ri['byArtist'][r['id']] and all(ri['byArtist'][a]==r['eventIds'] for a in r['profileIds']) for r in ri_rows))
    test('research_index_alias_count_exact',ri['extraAliasIndexEntries']==alias_index_entries)
    test('intelligence_queue_counts_exact',collections.Counter(x['process'] for x in gaps['gaps'])==gaps['counts'])
    test('local_artifact_robots_deny_indexing',(root/'robots.txt').read_text()=='User-agent: *\nDisallow: /\n')
    test('no_public_sitemap_intentionally',not (root/'sitemap.xml').exists())
    broken=[];refs=0
    for p in root.glob('*.html'):
        parser=LocalRefs();parser.feed(p.read_text(encoding='utf-8'))
        for tag,v in parser.targets:
            q=urllib.parse.urlsplit(v)
            if q.scheme or q.netloc or not q.path or q.path.startswith('/'):continue
            dest=(p.parent/urllib.parse.unquote(q.path)).resolve()
            refs+=1
            if root not in dest.parents and dest!=root or not dest.exists():
                broken.append({'page':p.name,'tag':tag,'path':q.path})
        test('noindex_'+p.name, 'noindex' in p.read_text(encoding='utf-8').lower())
    test('literal_relative_html_refs_exist',not broken)
    key=lambda x:(x.get('country','ES'),x.get('city','Madrid'),x['date'],x.get('venueId',x.get('venue')),re.sub(r'\W+',' ',x['title'].casefold()).strip())
    groups=collections.defaultdict(list)
    for x in e:groups[key(x)].append(x['id'])
    duplicates=[v for v in groups.values() if len(v)>1]
    numeric=lambda n:isinstance(n,(int,float)) and not isinstance(n,bool)
    invalid_scores=[x['id'] for x in e for f in ('hype','demandSignal','impact') if isinstance(x.get(f),(int,float)) and (not numeric(x[f]) or not 0<=x[f]<=100)]
    test('top_level_numeric_scores_in_bounds',not invalid_scores)
    tickets=[x.get('ticket') for x in e if isinstance(x.get('ticket'),str) and x.get('ticket')]
    test('literal_ticket_link_syntax',all(valid_https(x) for x in tickets))
    counters={'events':len(e),'madrid':len(m['events']),'worldwide':len(w['events']),'graph_profiles':len(artists),'graph_relationships':len(rows),'queue_gaps':len(gaps['gaps']),'queue_counts':gaps['counts'],'gap_reasons':dict(collections.Counter(x['reason'] for x in gaps['gaps'])),'duplicate_normalized_listing_groups':duplicates,'asserted_ticket_url_count':len(tickets),'literal_relative_html_link_count':refs,'broken_relative_links':broken,'invalid_numeric_score_ids':invalid_scores,'countries_all':len({x.get('country','ES') for x in e}),'cities_all':len({(x.get('country','ES'),x.get('city','Madrid')) for x in e}),'first_date':min(x['date'] for x in e),'last_date':max(x['date'] for x in e),'full_coverage_certified':False}
    return {'checks':checks,'counts':counters,'build':build}

class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'AAA-P6-local-qa/1.0','Accept-Encoding':'identity'}),timeout=12) as res:
        return res.status,res.geturl(),res.read(20_000_001)

def http_checks(root):
    paths=sorted(str(p.relative_to(root)) for p in root.rglob('*') if p.is_file())
    results=[]
    srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
    base=f'http://127.0.0.1:{srv.server_port}/'
    try:
        for path in paths:
            expect=sha((root/path).read_bytes());status,actual,b=get(base+urllib.parse.quote(path))
            results.append({'path':path,'status':status,'sha256':sha(b),'identical':status==200 and actual==base+urllib.parse.quote(path) and sha(b)==expect})
        status,actual,b=get(base)
        return {'files':results,'index_route_exact':status==200 and sha(b)==sha((root/'index.html').read_bytes())}
    finally:srv.shutdown();srv.server_close();t.join()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=pathlib.Path);p.add_argument('--sha');p.add_argument('--output',required=True,type=pathlib.Path);a=p.parse_args()
    res=audit(a.root,a.sha);res['http']=http_checks(a.root);res['checks']['http_all_identical']=all(x['identical'] for x in res['http']['files']) and res['http']['index_route_exact']
    res['checked_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();res['offline_only']=True
    a.output.write_text(json.dumps(res,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print(f"{sum(res['checks'].values())}/{len(res['checks'])} checks; {sum(x['identical'] for x in res['http']['files'])}/{len(res['http']['files'])} HTTP exact; failed={[k for k,v in res['checks'].items() if not v]}")
    if not all(res['checks'].values()):raise SystemExit(1)

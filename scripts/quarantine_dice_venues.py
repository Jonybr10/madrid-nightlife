#!/usr/bin/env python3
"""Derive publication-only OCR venue assets. The raw repository capture is never edited."""
import argparse, collections, copy, hashlib, json, pathlib, re, unicodedata
POLICY='explicit_ocr_test_or_tbd_venue_label_v1'

def explicit(name):
    n=' '.join(''.join(c for c in unicodedata.normalize('NFKD',str(name)) if not unicodedata.category(c).startswith('M')).lower().split())
    return n in ('test','tbd','tbd nyc') or any(re.fullmatch(p,n) for p in (r'test venue(?: [a-z0-9][a-z0-9 .,-]*)?',r'[a-z0-9][a-z0-9 .,-]* test venue',r'venue tbd(?:\s*,\s*.+)?',r"[a-z0-9][a-z0-9 .'-]* tbd\s*\(\d{4,6}\)"))

def counts(rows):
    countries=collections.Counter(r[7] for r in rows if r[7])
    localities=collections.Counter((r[7],r[8]) for r in rows if r[7] and r[8])
    review=collections.Counter(r[6] for r in rows)
    return countries,localities,review

def require(ok,message):
    if not ok: raise ValueError(message)

def derive(source,stage):
    source=pathlib.Path(source).resolve();stage=pathlib.Path(stage).resolve();require(source!=stage,'stage cannot be source root')
    raw_path=source/'catalog/dice/venues.json'
    require(raw_path.is_file(),'raw capture missing')
    load=lambda p:json.loads(p.read_bytes())
    raw_bytes=raw_path.read_bytes();raw=json.loads(raw_bytes);manifest=load(source/'catalog/dice/manifest.json');geo=load(source/'catalog/dice/geography.json');links=load(source/'catalog/dice/candidate-links.json');source_world=load(source/'catalog/world-events.json');world=load(stage/'catalog/world-events.json')
    rows=raw['rows'];require(all(isinstance(r,list) and len(r)==10 for r in rows),'bad raw row shape');require(len({tuple(r[:3]) for r in rows})==len(rows),'duplicate raw locator')
    require('publicationQuarantine' not in raw,'expected raw capture, not previously filtered asset')
    keep=[r for r in rows if not explicit(r[3])];removed=[r for r in rows if explicit(r[3])]
    require(len(rows)==len(keep)+len(removed),'partition inconsistency');require(not any(explicit(r[3]) for r in keep),'explicit label leaked')
    excluded_ids={tuple(r[:3]) for r in removed};require(not any(tuple(x['locator']) in excluded_ids for x in links.get('venues',[])),'crosswalk references quarantined raw locator; manual review required')
    rc,rl,rr=counts(rows);pc,pl,pr=counts(keep);xc,xl,xr=counts(removed)
    before=manifest['venues'];require((before['rows'],before['countryCandidates'],before['localityCandidates'],before['countries'],before['distinctLocalityStrings'],before['reviewStatusCounts'])==(len(rows),sum(rc.values()),sum(rl.values()),len(rc),len(rl),dict(rr)),'raw manifest counts do not reconcile')
    require(geo['countryCounts']==dict(rc) and {(x['country'],x['locality']):x['count'] for x in geo['localities']}==dict(rl),'raw geography does not reconcile')
    # Metadata reveals counts and a digest, not removed names/locators. The raw repository asset remains the review evidence.
    scope_counts=collections.Counter((r[7] or None,r[8] or None) for r in removed)
    qmeta={'policy':POLICY,'rawRowCount':len(rows),'publishedCandidateRowCount':len(keep),'excludedRowCount':len(removed),'rawCaptureSHA256':hashlib.sha256(raw_bytes).hexdigest(),'excludedRowsPublished':False,'scopeCounts':[{'country':c,'locality':l,'count':n} for (c,l),n in sorted(scope_counts.items(),key=lambda x:((x[0][0] or ''),(x[0][1] or '')))],'note':'Explicit source labels of test or TBD location; withheld from candidate inventory, no identity / activity / source verification implied. Raw evidence retained in repository.'}
    public=copy.deepcopy(raw);public['rows']=keep;public['publicationQuarantine']=qmeta
    out_manifest=copy.deepcopy(manifest);mv=out_manifest['venues'];mv.update({'rows':len(keep),'countryCandidates':sum(pc.values()),'localityCandidates':sum(pl.values()),'countries':len(pc),'distinctLocalityStrings':len(pl),'reviewStatusCounts':dict(pr),'publicationQuarantine':qmeta})
    out_geo=copy.deepcopy(geo);out_geo['countryCounts']=dict(pc);out_geo['localities']=[{'country':c,'locality':l,'count':n} for (c,l),n in sorted(pl.items(),key=lambda x:(-x[1],x[0][0],x[0][1]))];out_geo['publicationQuarantine']={'policy':POLICY,'rawCountryCandidateRows':sum(rc.values()),'publishedCountryCandidateRows':sum(pc.values()),'rawLocalityCandidateRows':sum(rl.values()),'publishedLocalityCandidateRows':sum(pl.values()),'excludedRowCount':len(removed),'rawCaptureSHA256':qmeta['rawCaptureSHA256']}
    # Reconcile the public discovery queue with the same exact raw candidate rows. Preserve all independent event/venue/source and research evidence.
    queue=copy.deepcopy(source_world['coverageQueue']);raw_loc_total=0;public_loc_total=0;raw_country_total=0;public_country_total=0;raw_unresolved_total=0;public_unresolved_total=0;seen_loc=set();seen_country=set()
    for r in queue['rows']:
        k={(r['country'],x) for x in r.get('sourceLocalities',[r['city']])};require(not(seen_loc & (k & set(rl))),'raw locality mapped more than once');seen_loc|=k & set(rl)
        old=sum(rl[x] for x in k);new=sum(pl[x] for x in k);d=old-new;require(r.get('candidateVenueRows',0)==old,'raw locality queue count mismatch')
        raw_loc_total+=old;public_loc_total+=new
        if d:
            r['candidateVenueRows']=new;r['rawCandidateVenueRows']=old;r['quarantinedOcrVenueRows']=d
            if new==0 and not r.get('documentedVenueCount') and not r.get('eventCount') and not r.get('sourceLinks'):
                r['locationStatus']='quarantined_ocr_placeholder_only';r['nextAction']='Locality string from withheld OCR placeholder only; no public venue candidates. Independent locality/source review remains pending.'
    for r in queue['countryRows']:
        c=r['country'];require(c not in seen_country,'duplicate country queue');seen_country.add(c)
        old=rc[c];new=pc[c];u0=old-sum(n for (cc,l),n in rl.items() if cc==c);u1=new-sum(n for (cc,l),n in pl.items() if cc==c)
        require(r.get('candidateVenueRows',0)==old and r.get('unresolvedLocalityRows',0)==u0,'raw country queue count mismatch');raw_country_total+=old;public_country_total+=new;raw_unresolved_total+=u0;public_unresolved_total+=u1
        if old!=new:r['candidateVenueRows']=new;r['rawCandidateVenueRows']=old;r['quarantinedOcrVenueRows']=old-new
        if u0!=u1:r['unresolvedLocalityRows']=u1;r['rawUnresolvedLocalityRows']=u0;r['quarantinedUnresolvedLocalityRows']=u0-u1
    require((raw_loc_total,public_loc_total,raw_country_total,public_country_total,raw_unresolved_total,public_unresolved_total)==(sum(rl.values()),sum(pl.values()),sum(rc.values()),sum(pc.values()),sum(rc.values())-sum(rl.values()),sum(pc.values())-sum(pl.values())),'queue totals do not reconcile')
    require(set(rl)==seen_loc and set(rc)<=seen_country,'raw queue lacks geography records')
    queue['publicationQuarantine']={'policy':POLICY,'rawCountryCandidateRows':raw_country_total,'publishedCountryCandidateRows':public_country_total,'rawLocalityCandidateRows':raw_loc_total,'publishedLocalityCandidateRows':public_loc_total,'rawUnresolvedLocalityRows':raw_unresolved_total,'publishedUnresolvedLocalityRows':public_unresolved_total,'excludedVenueRows':len(removed),'rawCaptureSHA256':qmeta['rawCaptureSHA256']}
    world['coverageQueue']=queue
    return {'catalog/dice/venues.json':public,'catalog/dice/manifest.json':out_manifest,'catalog/dice/geography.json':out_geo,'catalog/world-events.json':world},qmeta

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-root',type=pathlib.Path,required=True);p.add_argument('--stage-root',type=pathlib.Path,required=True);p.add_argument('--check',action='store_true');a=p.parse_args();derived,metadata=derive(a.source_root,a.stage_root)
    # Derive and verify all objects before writing any file; write only to stage.
    for rel,value in derived.items():
        target=a.stage_root/rel;require(target.is_file() and not target.is_symlink(),'stage target absent or symlink: '+rel);require(a.stage_root.resolve() in target.resolve().parents,'stage path escape')
    for rel,value in derived.items():
        target=a.stage_root/rel
        if a.check:require(json.loads(target.read_bytes())==value,'staged derivation differs: '+rel)
        else:target.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    print(json.dumps({k:metadata[k] for k in ['policy','rawRowCount','publishedCandidateRowCount','excludedRowCount','rawCaptureSHA256']},ensure_ascii=False))
if __name__=='__main__':main()

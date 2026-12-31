#!/usr/bin/env python3
"""Reconcile date-independent listing inventory from already stored records.
No external source, no new event/locality identity research, no date or status changes.
"""
import argparse,collections,copy,json,pathlib,re

POLICY='exact_stored_listing_inventory_v1'
LOCATION_CONFLICTS={('aaa-artist-be-genk-de-plas-2027-05-14-extrema-outdoor-belgium-2027','BE','Genk'):'Localización oficial Houthalen-Helchteren discrepa del campo Genk'}

def need(ok,msg):
    if not ok: raise ValueError(msg)

def city_key(c,s):
    need(isinstance(c,str) and re.fullmatch(r'[A-Z]{2}',c) and isinstance(s,str) and s.strip()==s and bool(s),'invalid exact country/city key')
    return c,s

def reconcile(madrid,world,geography):
    """Return a deep-copied coverage queue only. Existing research and OCR provenance preserved."""
    q=copy.deepcopy(world['coverageQueue']); rows=q['rows']; countries=q['countryRows']
    by_city={city_key(r['country'],r['city']):r for r in rows}; by_country={r['country']:r for r in countries}
    need(len(by_city)==len(rows) and len(by_country)==len(countries),'duplicate coverage slot')
    evs=world['events']; venues={v['id']:v for v in world['venues']}; need(len(venues)==len(world['venues']),'duplicate venue')
    ids=[e['id'] for e in madrid['events']+evs];need(len(ids)==len(set(ids)),'duplicate event')
    actual=collections.defaultdict(list); country_counts=collections.Counter(); held=[]
    for e in evs:
        k=city_key(e['country'],e['city']);v=venues.get(e['venueId']);need(v is not None and (v['country'],v['city'])==k,'venue locality mismatch: '+e['id']);country_counts[k[0]]+=1
        conflict=LOCATION_CONFLICTS.get((e['id'],*k))
        if conflict:
            need(conflict in (e.get('sourceEvidenceNote') or ''),'known locality conflict evidence changed; re-review required')
            held.append({'eventId':e['id'],'storedCountry':k[0],'storedCity':k[1],'reason':'stored_locality_conflict_not_assigned','sourceNoteBasis':conflict});continue
        actual[k].append(e)
    rawloc={(r['country'],r['locality']):r['count'] for r in geography['localities']};rawcountry=geography['countryCounts']
    # Madrid is an operational market, not a city/municipality assertion for all venues.
    mk=('ES','Madrid');need(not actual.get(mk),'Madrid worldwide duplicates dedicated market')
    if mk in by_city:
        need(by_city[mk].get('operationalDataset')=='agenda.json','Madrid slot scope not explicit')
        by_city[mk]['eventCount']=len(madrid['events'])
    else:
        need(not madrid['events'],'dedicated Madrid queue missing')
    for k,r in by_city.items():
        if k!=mk:r['eventCount']=len(actual.get(k,[]))
    # New rows are existing catalog keys only, never verified geography or coverage.
    for k in sorted(set(actual)-set(by_city)):
        events=actual[k]; regions={e.get('regionId') for e in events}
        regions.update(venues[e['venueId']].get('regionId') for e in events)
        if len(regions)!=1 or None in regions or '' in regions:
            held.extend({'eventId':e['id'],'storedCountry':k[0],'storedCity':k[1],'reason':'stored_region_conflict_or_unknown_not_assigned'} for e in events); continue
        need(not rawloc.get(k),'missing scope has unresolved raw candidate mapping; re-review required')
        r={'country':k[0],'city':k[1],'regionId':next(iter(regions)),'candidateVenueRows':0,'sourceLocalities':[],'eventCount':len(events),'historicCount':None,'heldCount':None,'coordinatesCount':None,'lastResearchAt':None,'sourceLinks':[],'locationStatus':'stored_catalog_market_pending_independent_review','researchStatus':'inventory_only_unreviewed','nextAction':'Revisar localidad y fuentes con permiso; inventario almacenado, no investigación nueva ni cobertura comprobada.'}
        rows.append(r);by_city[k]=r
    for c,r in by_country.items():r['eventCount']=country_counts[c]
    for c in sorted(set(country_counts)-set(by_country)):
        need(not rawcountry.get(c),'missing country has unresolved raw candidate mapping; re-review required')
        r={'country':c,'city':None,'candidateVenueRows':0,'unresolvedLocalityRows':0,'eventCount':country_counts[c],'historicCount':None,'lastResearchAt':None,'researchStatus':'inventory_only_unreviewed','nextAction':'Revisar fuentes y localidades; inventario almacenado, no investigación nueva ni cobertura comprobada.'};countries.append(r);by_country[c]=r
    # Country totals include all stored world listings; disputed city assignment stays in a separate queue.
    total_world=sum(r['eventCount'] for k,r in by_city.items() if k!=mk); total_country=sum(r['eventCount'] for r in countries)
    need(total_world+len(held)==len(evs) and total_country==len(evs),'inventory reconciliation mismatch')
    q['storedListingCounters']={'policy':POLICY,'basis':'Existing catalog event identities only; date-independent listing counts, not actual events in market, freshness, attendance or availability. Madrid managed market is separate from world countries. Prior historic/held/research snapshots not recomputed.','worldStoredRecords':len(evs),'worldAssignedMarketRecords':total_world,'worldUnassignedLocalityRecords':len(held),'worldCountryRecords':total_country,'madridManagedMarketRecords':len(madrid['events']),'worldMarketsWithAssignedStoredRecords':sum(k!=mk and r['eventCount']>0 for k,r in by_city.items()),'worldMarketsWithoutStoredRecords':sum(k!=mk and not r['eventCount'] for k,r in by_city.items()),'worldCountriesWithStoredRecords':sum(r['eventCount']>0 for r in countries),'worldCountriesWithoutStoredRecords':sum(not r['eventCount'] for r in countries),'globalCoverageVerified':None,'sourceContentReverified':False,'unassignedLocalityRecords':sorted(held,key=lambda r:r['eventId'])}
    return q

def load(p): return json.loads(p.read_bytes())
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--check',action='store_true');a=p.parse_args();root=a.root;path=root/'catalog/world-events.json';world=load(path);q=reconcile(load(root/'agenda.json'),world,load(root/'catalog/dice/geography.json'))
    if a.check:need(q==world['coverageQueue'],'stale stored listing inventory counters')
    else:world['coverageQueue']=q;path.write_text(json.dumps(world,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print(json.dumps(q['storedListingCounters'],ensure_ascii=False))
if __name__=='__main__':main()

"""Independent worldwide inventory/horizon and rights readiness, local evidence only."""
import argparse,calendar,collections,datetime as dt,json,os,pathlib,re
from label_research_queue import valid_date,source_ok
from source_access_gate import evaluate
COUNTRY=re.compile(r'[A-Z]{2}')
STATUS={'listed':'announced','anunciado':'announced','announced':'announced','cancelled':'cancelled','cancelado':'cancelled','postponed':'postponed','aplazado':'postponed'}
EXPLICIT_GRANULARITY={'event_detail','event','event_specific','artist_calendar','listing'}
def text(x):return isinstance(x,str) and x.strip()==x and bool(x)
def key(country,city):return (country,city) if isinstance(country,str) and COUNTRY.fullmatch(country) and text(city) else (None,None)
def horizon(day):
 if not valid_date(day):raise ValueError('invalid as-of')
 d=dt.date.fromisoformat(day);month=(d.month-1)+3;y=d.year+month//12;m=month%12+1;return dt.date(y,m,min(d.day,calendar.monthrange(y,m)[1])).isoformat()
def temporal(e,day,limit):
 start=e.get('date');end=e.get('endDate') if e.get('endDate') is not None else start
 if not valid_date(start) or not valid_date(end) or end<start:return 'invalid_date_range_held'
 if end<day:return 'past_date'
 if start>limit:return 'future_beyond_horizon'
 if start<day<=end:return 'overlapping_horizon_started'
 if start==day:return 'starts_today'
 return 'future_within_horizon'
def require_rows(obj,k):
 v=obj.get(k)
 if not isinstance(v,list):raise ValueError('invalid list '+k)
 return v
def queue_count(r,k):
 v=r.get(k)
 return v if type(v) is int and v>=0 else None
def metric(rows):
 return {'listedRecords':len(rows),'timeStates':dict(collections.Counter(r['timeState'] for r in rows)),'statusStates':dict(collections.Counter(r['listingStatus'] for r in rows)),'announcedInHorizon':sum(r['announcedInHorizon'] for r in rows),'sourceEvidenceStates':dict(collections.Counter(r['sourceEvidenceState'] for r in rows))}
def build_worldwide(madrid,world,day):
 end=horizon(day);gate_cache={};date_gate=dt.datetime.fromisoformat(day+'T23:59:59+00:00')
 def gate(u):
  if not source_ok(u):return {'eligible':False,'reasons':['INVALID_OR_MISSING_SOURCE'],'origin':None,'networkRequests':0}
  if u not in gate_cache:gate_cache[u]=evaluate(u,now=date_gate)
  return gate_cache[u]
 rows=[];seen=set();by_market=collections.defaultdict(list);by_country=collections.defaultdict(list)
 for scope,data in (('madrid_market',madrid),('world',world)):
  for e in require_rows(data,'events'):
   if not isinstance(e,dict) or not text(e.get('id')) or e['id'] in seen:raise ValueError('noncanonical or duplicate event identity')
   seen.add(e['id']);k=('ES','Madrid') if scope=='madrid_market' else key(e.get('country'),e.get('city'));t=temporal(e,day,end);st=STATUS.get(e.get('status'),'unknown_status_held');source=e.get('source');g=gate(source);gran=e.get('sourceGranularity');checked=e.get('checkedAt');source_state='missing_or_invalid' if not source_ok(source) else 'event_specific_source_recorded' if gran in ('event_detail','event','event_specific') else 'artist_calendar_source_recorded' if gran=='artist_calendar' else 'listing_source_recorded' if gran=='listing' else 'source_url_granularity_unbound'
   row={'scope':scope,'eventId':e['id'],'country':k[0],'city':k[1],'worldLocationKnown':k[0] is not None if scope=='world' else None,'startDate':e.get('date'),'endDate':e.get('endDate') if e.get('endDate') is not None else e.get('date'),'timeState':t,'listingStatus':st,'announcedInHorizon':st=='announced' and t in ('starts_today','overlapping_horizon_started','future_within_horizon'),'sourceEvidenceState':source_state,'source':source if source_ok(source) else None,'sourceCheckedDate':checked if valid_date(checked) and checked<=day else None,'sourceEligibility':g['eligible'],'sourceRightsReasons':g['reasons'],'sourceOrigin':g.get('origin'),'actualOccurrenceVerified':None,'actualAvailabilityVerified':None,'globalCoverageVerified':None};rows.append(row);by_market[(scope,*k)].append(row);by_country[(scope,k[0])].append(row)
 q=world.get('coverageQueue');
 if not isinstance(q,dict):raise ValueError('coverage queue missing')
 cityq={};countryq={}
 for r in require_rows(q,'rows'):
  k=key(r.get('country'),r.get('city'))
  if k==(None,None) or k in cityq:raise ValueError('invalid or duplicate exact queue locality')
  cityq[k]=r
 for r in require_rows(q,'countryRows'):
  c=r.get('country')
  if not isinstance(c,str) or not COUNTRY.fullmatch(c) or c in countryq:raise ValueError('invalid or duplicate exact queue country')
  countryq[c]=r
 # Madrid is a separate market, even for the Madrid OCR queue entry.
 scopekeys=set(by_market)|{('madrid_market' if r.get('operationalDataset')=='agenda.json' and k==('ES','Madrid') else 'world',*k) for k,r in cityq.items()};market_rows=[]
 for scope,c,city in sorted(scopekeys,key=lambda k:tuple(str(x) for x in k)):
  r=cityq.get((c,city)) if not (scope=='world' and cityq.get((c,city),{}).get('operationalDataset')=='agenda.json') else None
  actual=by_market[(scope,c,city)];stats=metric(actual);qcount=queue_count(r,'eventCount') if r else None;state='unknown_location_held' if c is None else 'market_has_stored_listings' if actual else 'no_stored_listings_not_no_events'
  market_rows.append({'scope':scope,'country':c,'city':city,'state':state,'queueListedCountSnapshot':qcount,'queueRowPresent':r is not None,'candidateVenueRowsSnapshot':queue_count(r,'candidateVenueRows') if r else None,'queueCountMatchesExactInventory':qcount==len(actual) if qcount is not None and scope=='world' else None,'queueResearchState':r.get('researchStatus') if r else None,'horizonState':'announced_records_present' if stats['announcedInHorizon'] else 'no_announced_records_in_horizon_not_no_events','stats':stats,'verifiedCoverage':None})
 countrykeys=set(by_country)|{('world',c) for c in countryq};country_rows=[]
 for scope,c in sorted(countrykeys,key=lambda k:tuple(str(x) for x in k)):
  r=countryq.get(c) if scope=='world' else None;actual=by_country[(scope,c)];stats=metric(actual);qcount=queue_count(r,'eventCount') if r else None
  country_rows.append({'scope':scope,'country':c,'state':'unknown_location_held' if c is None else 'country_has_stored_listings' if actual else 'no_stored_listings_not_no_events','queueRowPresent':r is not None,'queueListedCountSnapshot':qcount,'queueCountMatchesExactInventory':qcount==len(actual) if qcount is not None else None,'candidateVenueRowsSnapshot':queue_count(r,'candidateVenueRows') if r else None,'unresolvedLocalityRowsSnapshot':queue_count(r,'unresolvedLocalityRows') if r else None,'stats':stats,'verifiedCoverage':None})
 registry=[]
 for scope,data,field in (('madrid_market',madrid,'sourceRegistry'),('world',world,'sources')):
  for r in require_rows(data,field):
   u=r.get('url');g=gate(u);registry.append({'scope':scope,'name':r.get('name'),'url':u if source_ok(u) else None,'origin':g.get('origin'),'eligible':g['eligible'],'reasons':g['reasons']})
 rows.sort(key=lambda r:r['eventId']);stats=metric(rows);worldmarkets=[r for r in market_rows if r['scope']=='world'];worldcountries=[r for r in country_rows if r['scope']=='world'];counts={'events':len(rows),'madridMarketEvents':sum(r['scope']=='madrid_market' for r in rows),'worldEvents':sum(r['scope']=='world' for r in rows),'marketRows':len(market_rows),'countryRows':len(country_rows),'worldQueueMarketRows':len(cityq),'worldQueueCountryRows':len(countryq),'worldMarketsWithStoredListings':sum(bool(r['stats']['listedRecords']) for r in worldmarkets),'worldMarketsNoStoredListings':sum(not r['stats']['listedRecords'] for r in worldmarkets),'worldMarketsWithListingsButNoQueueRow':sum(bool(r['stats']['listedRecords']) and not r['queueRowPresent'] for r in worldmarkets),'worldCountriesWithStoredListings':sum(bool(r['stats']['listedRecords']) for r in worldcountries),'worldCountriesNoStoredListings':sum(not r['stats']['listedRecords'] for r in worldcountries),'worldCountriesWithListingsButNoQueueRow':sum(bool(r['stats']['listedRecords']) and not r['queueRowPresent'] for r in worldcountries),'worldMarketsQueueCountDiscrepancies':sum(r['queueCountMatchesExactInventory'] is False for r in worldmarkets),'worldCountriesQueueCountDiscrepancies':sum(r['queueCountMatchesExactInventory'] is False for r in worldcountries),'sourceRegistryRows':len(registry),'distinctValidSourceURLsEvaluated':len(gate_cache),'eligibleEventSources':sum(r['sourceEligibility'] for r in rows),'eligibleRegistrySources':sum(r['eligible'] for r in registry),'networkRequests':0}
 return {'schemaVersion':1,'mode':'independent_worldwide_inventory_readiness','asOf':day,'horizonEndInclusive':end,'counts':counts,'inventory':stats,'eventRows':rows,'marketRows':market_rows,'countryRows':country_rows,'sourceRegistryRows':registry,'sourceEligibilityReasons':dict(collections.Counter(reason for r in rows for reason in r['sourceRightsReasons'])),'globalCoverageVerified':None,'actualAvailabilityCoverage':None,'externalIngestionExecuted':False,'sourceContentReverified':False,'policy':'Date-only catalog scope, rolling three calendar months inclusive, past preserved; cancelled/postponed/unknown excluded from announced horizon. Madrid market not municipality; exact world keys only, no fuzzy matching or OCR promotion. No stored records is not no events. Queue counters are stored snapshots, not fresh or authoritative totals. Source-access gates are offline, not rights approval or ingestion; no network, external discovery, event occurrence or availability verified.'}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--madrid',required=True);p.add_argument('--world',required=True);p.add_argument('--as-of',required=True);p.add_argument('--output',required=True);a=p.parse_args();read=lambda x:json.loads(pathlib.Path(x).read_bytes());d=build_worldwide(read(a.madrid),read(a.world),a.as_of);raw=json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();os.umask(0o077)
 with os.fdopen(os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(raw)
 print(json.dumps({k:v for k,v in d.items() if k not in ('eventRows','marketRows','countryRows','sourceRegistryRows')},sort_keys=True))
if __name__=='__main__':main()

"""Independent city and venue structural/evidence readiness. No network, geocoding or catalog writes."""
import argparse,collections,datetime,hashlib,json,math,os,pathlib,re
from label_research_queue import source_ok,valid_date
UNKNOWN={'','unknown','n/d','n/a','-','pending','pendiente','desconocido'}
def text(x):return isinstance(x,str) and x.strip()==x and x.casefold() not in UNKNOWN
def stamp(x,day):
 if valid_date(x):return x<=day
 try:
  d=datetime.datetime.fromisoformat(x.replace('Z','+00:00'));return d.tzinfo is not None and d.date().isoformat()<=day
 except (ValueError,TypeError,AttributeError):return False
def rows(o,k):
 v=o.get(k)
 if not isinstance(v,list):raise ValueError('invalid rows: '+k)
 return v
def index(data,key):
 out={}
 for r in rows(data,key):
  if not isinstance(r,dict) or not text(r.get('id')) or r['id'] in out:raise ValueError('invalid or duplicate '+key+' id')
  out[r['id']]=r
 return out
def pair(a,b):
 if a is None and b is None:return 'unknown'
 if any(type(x) not in (int,float) for x in (a,b)) or not (-90<=a<=90 and -180<=b<=180) or not all(math.isfinite(x) for x in (a,b)) or (a==0 and b==0):return 'invalid_pair'
 return 'numeric'
def coord_receipt(e,day):
 return isinstance(e,dict) and source_ok(e.get('source')) and text(e.get('sourceAuthority')) and text(e.get('matchedAddress')) and stamp(e.get('checkedAt'),day) and any(isinstance(e.get(k),str) and re.fullmatch(r'[0-9a-f]{64}',e[k]) for k in ('rawSHA256','factSHA256'))
def ocr_marked(r):
 return any(isinstance(r.get(k),str) and re.search(r'(?:^|[_\s-])ocr(?:$|[_\s-])|screenshot|staging_ocr',r[k],re.I) for k in ('sourceType','sourceGranularity','recordStatus','status','sourceProvider'))
def venue_state(v,day):
 a,b=v.get('lat'),v.get('lon');state=pair(a,b);nested=v.get('coordinates');receipt=v.get('coordinateEvidence')
 if isinstance(nested,dict):
  p=pair(nested.get('lat'),nested.get('lon'))
  if p=='invalid_pair' or (p=='numeric' and (state!='numeric' or (a,b)!=(nested['lat'],nested['lon']))):state='conflicting_pair'
  elif state=='numeric' and p=='numeric' and source_ok(nested.get('source')) and stamp(nested.get('checkedAt'),day):state='source_bound_numeric_pair_recorded'
 if state=='numeric':state='source_record_receipt_unbound_pair' if coord_receipt(receipt,day) else 'numeric_unbound'
 address=v.get('address');ev=v.get('addressEvidence');astate='unknown'
 if v.get('addressConflict'):astate='conflict'
 elif text(address):
  astate='text_unbound'
  if isinstance(ev,dict):
   source=ev.get('source') or ev.get('url');checked=ev.get('checkedAt') or ev.get('observedAt');explicit=ev.get('observedAddress')
   if explicit is not None and explicit!=address:astate='conflict'
   elif source_ok(source) and stamp(checked,day):astate='source_bound_text_recorded' if explicit==address else 'source_note_recorded_unbound'
  elif source_ok(v.get('addressSource')) and stamp(v.get('addressCheckedAt'),day):astate='source_note_recorded_unbound'
 if v.get('isPlaceholder') or ocr_marked(v):state='held_placeholder_or_ocr';astate='held_placeholder_or_ocr'
 return {'coordinates':state,'address':astate,'entranceVerified':False,'municipalityVerified':None,'coordinateReceiptRecorded':coord_receipt(receipt,day),'sourceContentReverified':False}
def territory_index(world):
 out={}
 for r in rows(world.get('territory',{}),'subdivisions'):
  if not isinstance(r,dict) or not text(r.get('id')) or r['id'] in out or not text(r.get('country')) or not isinstance(r.get('cities'),list) or not all(text(c) for c in r['cities']):raise ValueError('invalid subdivision')
  out[r['id']]=(r['country'],set(r['cities']))
 return out
def region_state(row,territory):
 c,city,rid=row.get('country'),row.get('city'),row.get('regionId')
 if not text(c) or not re.fullmatch(r'[A-Z]{2}',c) or not text(city):return 'city_unknown_or_invalid'
 if rid is None:return 'region_unknown'
 if not text(rid) or rid not in territory:return 'region_unmapped'
 rc,citylist=territory[rid]
 if rc!=c:return 'region_country_conflict'
 if city not in citylist:return 'region_city_unbound'
 return 'exact_territory_market_key'
def audit_dice(manifest,venues,geography,review,links, *, derived_proof=None):
 if (manifest is None and venues is None and geography is None and review is None and links is None):return {'state':'not_supplied','canonicalContribution':0}
 if not all(isinstance(x,dict) for x in (manifest,venues,geography,review,links)):raise ValueError('incomplete DICE quarantine input')
 if manifest.get('status')!='ocr_staging_not_canonical' or venues.get('recordStatus')!='staging_ocr_unverified' or geography.get('status')!='candidate_only_not_verified' or links.get('status')!='needs_identity_review' or manifest.get('crosswalk',{}).get('automaticMerges')!=0:raise ValueError('unexpected DICE quarantine status')
 vrows=rows(venues,'rows');fields=venues.get('fields');expected=manifest['venues'];rrows=rows(review,'rows');loc=rows(geography,'localities');country=geography.get('countryCounts')
 if not isinstance(fields,list) or len(fields)!=len(set(fields)) or any(not isinstance(r,list) or len(r)!=len(fields) for r in vrows):raise ValueError('invalid DICE venue schema')
 required=['page','column','row','countryCandidate','localityCandidate','reviewStatus'];ix={k:fields.index(k) for k in required}
 keys=[tuple(r[ix[k]] for k in ('page','column','row')) for r in vrows]
 counts=collections.Counter(r[ix['reviewStatus']] for r in vrows);countries=collections.Counter(r[ix['countryCandidate']] for r in vrows if text(r[ix['countryCandidate']]));localities=[(r[ix['countryCandidate']],r[ix['localityCandidate']]) for r in vrows if text(r[ix['localityCandidate']])];locality_count=collections.Counter(localities)
 geo_count={(r.get('country'),r.get('locality')):r.get('count') for r in loc}
 link_artists=rows(links,'artists');link_venues=rows(links,'venues');cross=manifest['crosswalk'];
 checks=[len(vrows)==expected.get('rows'),dict(counts)==expected.get('reviewStatusCounts'),sum(countries.values())==expected.get('countryCandidates'),len(localities)==expected.get('localityCandidates'),len(countries)==expected.get('countries'),len(rrows)==manifest['review'].get('rows'),manifest['review'].get('excludedFromCandidateCounts') is True,dict(countries)==country, len(set(keys))==len(keys), len(loc)==len(geo_count), all(locality_count.get(k)==v for k,v in geo_count.items()),len(link_artists)==cross.get('artistCandidateLinks'),len(link_venues)==cross.get('venueCandidateLinks'),all(isinstance(r,dict) and text(r.get('aaaId')) and isinstance(r.get('locator'),list) and len(r['locator'])==3 and all(type(i) is int and i>0 for i in r['locator']) for r in link_artists+link_venues)]
 qmeta=venues.get('publicationQuarantine');mq=expected.get('publicationQuarantine');gq=geography.get('publicationQuarantine');extra={}
 if any(q is not None for q in (qmeta,mq,gq)):
  if not isinstance(qmeta,dict) or not isinstance(gq,dict) or qmeta!=mq:raise ValueError('incomplete derived DICE metadata')
  raw=qmeta.get('rawRowCount');pub=qmeta.get('publishedCandidateRowCount');excluded=qmeta.get('excludedRowCount');digest=qmeta.get('rawCaptureSHA256');scope=qmeta.get('scopeCounts',[])
  if not all(type(n) is int and n>=0 for n in (raw,pub,excluded)) or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):raise ValueError('invalid derived DICE counters or digest')
  if not isinstance(scope,list) or any(not isinstance(x,dict) or type(x.get('count')) is not int or x['count']<=0 for x in scope):raise ValueError('invalid derived DICE scope')
  from quarantine_dice_venues import POLICY
  checks += [qmeta.get('policy')==gq.get('policy')==POLICY, raw==pub+excluded and pub==len(vrows),qmeta.get('excludedRowsPublished') is False, sum(x['count'] for x in scope)==excluded,len({(x.get('country'),x.get('locality')) for x in scope})==len(scope),gq.get('rawCaptureSHA256')==digest,gq.get('excludedRowCount')==excluded,gq.get('publishedCountryCandidateRows')==sum(countries.values()),gq.get('publishedLocalityCandidateRows')==len(localities),gq.get('rawCountryCandidateRows')==sum(countries.values())+sum(x['count'] for x in scope if x.get('country')),gq.get('rawLocalityCandidateRows')==len(localities)+sum(x['count'] for x in scope if x.get('country') and x.get('locality')),derived_proof=={'rawCaptureSHA256':digest,'exactDerivedArtifact':True}]
  extra={'rawVenueCandidateRows':raw,'publishedVenueCandidateRows':pub,'excludedVenueCandidateRows':excluded,'rawCaptureSHA256':digest,'rawCaptureAndExactDerivedArtifactVerified':checks[-1]}
 # Distinct and geography counts must equal the actual candidate-only pairs.
 checks.extend([len(locality_count)==expected.get('distinctLocalityStrings'),dict(locality_count)==geo_count])
 return {'state':'quarantine_metadata_consistent' if all(checks) else 'quarantine_metadata_discrepancy','checksPassed':sum(checks),'checksTotal':len(checks),'venueCandidateRows':len(vrows),'countryCandidateRows':sum(countries.values()),'localityCandidateRows':len(localities),'distinctCountryLocalityPairs':len(locality_count),'reportedDistinctLocalityStrings':expected.get('distinctLocalityStrings'),'reviewRowsExcluded':len(rrows),'artistCandidateLinks':len(link_artists),'venueCandidateLinks':len(link_venues),'automaticMerges':0,'canonicalContribution':0,'verifiedCities':None,'verifiedVenues':None,**extra}
def build_readiness(madrid,world,day,dice=None, *, derived_proof=None):
 if not valid_date(day):raise ValueError('invalid as_of')
 territory=territory_index(world);counts=collections.Counter();coords=collections.Counter();addresses=collections.Counter();city=collections.defaultdict(collections.Counter);vr=[];er=[];seen_events=set();seen_venues=set()
 for scope,data in (('madrid_market',madrid),('world',world)):
  venues=index(data,'venues');events=index(data,'events')
  if seen_events&events.keys() or seen_venues&venues.keys():raise ValueError('cross-catalog canonical identity collision')
  seen_events.update(events);seen_venues.update(venues)
  for vid,v in sorted(venues.items()):
   st=venue_state(v,day);coords[st['coordinates']]+=1;addresses[st['address']]+=1;counts['venues']+=1
   key=('madrid_market','ES','Madrid') if scope=='madrid_market' else ('world',v.get('country'),v.get('city')) if text(v.get('country')) and text(v.get('city')) else ('world',None,None)
   city[key]['venues']+=1;city[key]['coordinates_'+st['coordinates']]+=1;city[key]['address_'+st['address']]+=1
   rstate='market_only' if scope=='madrid_market' else region_state(v,territory);counts['venue_region_'+rstate]+=1
   vr.append({'scope':scope,'venueId':vid,'cityKey':list(key),'regionId':v.get('regionId') if scope=='world' else None,'regionState':rstate,**st})
  for eid,e in sorted(events.items()):
   counts['events']+=1;vid=e.get('venueId') if scope=='world' else e.get('venue');venue=venues.get(vid) if text(vid) else None
   mismatch='venueId' in e and 'venue' in e and e['venueId']!=e['venue'];ocr=ocr_marked(e) or bool(venue and ocr_marked(venue));counts['ocr_marked_canonical_events']+=ocr
   if venue is None or mismatch:counts['unresolved_event_venue_links']+=1
   else:counts['exact_event_venue_links']+=1
   key=('madrid_market','ES','Madrid') if scope=='madrid_market' else ('world',e.get('country'),e.get('city')) if text(e.get('country')) and text(e.get('city')) else ('world',None,None)
   city[key]['events']+=1;rs='market_only' if scope=='madrid_market' else region_state(e,territory);conflict=False
   if scope=='world':
    conflict=bool(venue and any(e.get(k)!=venue.get(k) for k in ('country','city','regionId')));counts['world_event_location_conflicts']+=conflict;counts['world_event_'+rs]+=1
    if venue and not mismatch and not ocr and not conflict and not venue.get('isPlaceholder') and rs=='exact_territory_market_key':counts['exact_world_market_location_links']+=1
   er.append({'scope':scope,'eventId':eid,'venueId':vid if text(vid) else None,'exactVenueLink':venue is not None and not mismatch,'cityKey':list(key),'regionId':e.get('regionId') if scope=='world' else None,'regionState':rs,'locationConflict':conflict,'ocrHeld':ocr,'marketOnly':scope=='madrid_market'})
 for k in ('unresolved_event_venue_links','exact_event_venue_links','world_event_location_conflicts','world_event_region_unknown','exact_world_market_location_links','ocr_marked_canonical_events'):counts[k]+=0
 cr=[{'scope':k[0],'country':k[1],'city':k[2],'municipalityVerified':None,'counts':dict(sorted(v.items()))} for k,v in sorted(city.items(),key=lambda x:tuple(str(t) for t in x[0]))]
 q=audit_dice(*(dice if dice is not None else (None,)*5),derived_proof=derived_proof);return {'schemaVersion':1,'mode':'independent_city_venue_evidence_readiness','asOf':day,'counts':dict(sorted(counts.items())),'coordinateStates':dict(sorted(coords.items())),'addressStates':dict(sorted(addresses.items())),'cityRows':cr,'venueRows':vr,'eventRows':er,'diceQuarantine':q,'sourceContentReverified':False,'verifiedCityCoverage':None,'verifiedVenueCoverage':None,'confirmedEntranceCoordinates':None,'policy':'Exact raw event and venue IDs and explicit market keys only; Madrid catalog scope is not municipality identity. Structural market associations and stored source receipts are not factual revalidation, exact entrance coordinates or proven global coverage. DICE OCR never contributes canonical events/venues/cities.'}
def verify_derived(source,artifact):
 from quarantine_dice_venues import derive
 expected,meta=derive(source,artifact)
 for rel,data in expected.items():
  if json.loads((pathlib.Path(artifact)/rel).read_bytes())!=data:raise ValueError('derived DICE mismatch: '+rel)
 return {'rawCaptureSHA256':meta['rawCaptureSHA256'],'exactDerivedArtifact':True}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--madrid',required=True);p.add_argument('--world',required=True);p.add_argument('--dice-dir');p.add_argument('--raw-source-root');p.add_argument('--as-of',required=True);p.add_argument('--output',required=True);a=p.parse_args();read=lambda x:json.loads(pathlib.Path(x).read_bytes());dice=[read(pathlib.Path(a.dice_dir)/f) for f in ('manifest.json','venues.json','geography.json','review.json','candidate-links.json')] if a.dice_dir else None;proof=verify_derived(a.raw_source_root,pathlib.Path(a.dice_dir).parent.parent) if a.raw_source_root and dice and dice[1].get('publicationQuarantine') is not None else None;data=build_readiness(read(a.madrid),read(a.world),a.as_of,dice,derived_proof=proof);raw=json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();os.umask(0o077)
 with os.fdopen(os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(raw)
 print(json.dumps({k:v for k,v in data.items() if k not in ('cityRows','venueRows','eventRows')},sort_keys=True))

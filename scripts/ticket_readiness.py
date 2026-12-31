"""Independent offline ticket evidence readiness. No network, commerce, or current-stock certification."""
import argparse,collections,datetime,hashlib,json,math,os,pathlib,re
from label_research_queue import valid_date,source_ok
# Explicit supported ISO currency codes for this inventory; unknown code is held.
CURRENCIES=frozenset('EUR USD BRL JPY DKK ARS CZK AUD GBP THB CAD CHF NOK SEK PLN MXN COP CLP UYU PEN NZD SGD HKD KRW INR IDR MYR PHP TWD AED SAR ZAR TRY ILS HUF RON BGN ISK VND CNY'.split())
CHANNELS={'presale','door','guest_list'}
STATUSES={'sold_out_reported','guest_list_reported','guest_list_closed_reported','available_reported'}
HISTORICAL=re.compile(r'\b(hist[oó]ric[oa]s?|historical|not a current offer|no reconfirmad[oa]s?|not reconfirmed|registro anterior)\b',re.I)
GUEST=re.compile(r'\b(guest[ -]?list|lista de invitados)\b',re.I)
def text(x):return isinstance(x,str) and bool(x.strip())
def amount(x):return type(x) in (int,float) and math.isfinite(x) and 0<=x<=1e9
def currency(x):return isinstance(x,str) and x in CURRENCIES
def stamp(x,day):
 if valid_date(x):return x if x<=day else None
 if not isinstance(x,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})',x):return None
 try:
  d=datetime.datetime.fromisoformat(x.replace('Z','+00:00')).astimezone(datetime.timezone.utc).date().isoformat();return d if d<=day else None
 except ValueError:return None
def seq(v):return v if isinstance(v,list) else []
def bound_sources(e):return {v for v in [e.get('source'),e.get('ticket'),*seq(e.get('additionalSources'))] if source_ok(v)}
def row(e,day,scope):
 end=e.get('endDate') or e.get('date');date=e.get('date'); valid=valid_date(date) and valid_date(end) and date<=end; past=valid and end<day;time='past_date' if past else 'today_or_future' if valid else 'date_unverified';status=e.get('status');inactive=status in ('cancelled','postponed','cancelado','aplazado');note=' '.join(str(e.get(k) or '') for k in ('priceBasis','priceType'));historical=bool(HISTORICAL.search(note));sources=bound_sources(e); price=e.get('price');cur=e.get('currency');price_source=e.get('priceSource');seen=set();ads=[];history=[];invalid_hist=0;invalid_ads=0
 # History receipts are always historical observations; no arbitrary latest-price selection.
 for h in seq(e.get('priceHistory')):
  if not isinstance(h,dict) or not amount(h.get('price')) or not source_ok(h.get('source')) or not stamp(h.get('date'),day) or (h.get('currency') is not None and not currency(h['currency'])):invalid_hist+=1;continue
  component=('basePrice' in h or 'bookingFee' in h);fee_ok=not component or (amount(h.get('basePrice')) and amount(h.get('bookingFee')) and abs(h['basePrice']+h['bookingFee']-h['price'])<1e-6)
  if not fee_ok:invalid_hist+=1;continue
  history.append({'source':h['source'],'observedOn':stamp(h['date'],day),'amount':h['price'],'currency':h.get('currency'),'channel':None,'feeBreakdownRecorded':component,'state':'historical_observation_only'})
 for a in seq(e.get('advertisedTicketPrices')):
  if not isinstance(a,dict) or a.get('channel') not in CHANNELS or not amount(a.get('price')) or not currency(a.get('currency')) or not source_ok(a.get('source')) or a['source']!=price_source or a['source'] not in sources:invalid_ads+=1;continue
  key=(a['channel'],a['price'],a['currency'],a['source']);
  if key in seen:invalid_ads+=1;continue
  seen.add(key);dates=[h['observedOn'] for h in history if h['amount']==a['price'] and h['source']==a['source'] and h['currency'] in (None,a['currency'])];exactdates=[h['observedOn'] for h in history if h['amount']==a['price'] and h['source']==a['source'] and h['currency']==a['currency']];conflicting=[h for h in history if h['amount']==a['price'] and h['source']==a['source'] and h['currency'] not in (None,a['currency'])];ad_date=stamp(a.get('checkedAt'),day);event_date=stamp(e.get('checkedAt'),day)
  if conflicting:obs=None;basis='currency_conflict_held'
  elif 'checkedAt' in a and not ad_date:obs=None;basis='invalid_advertisement_date_held'
  elif ad_date:obs=ad_date;basis='explicit_advertisement_date'
  elif exactdates:obs=max(exactdates);basis='exact_amount_currency_source_history_date'
  elif dates:obs=max(dates);basis='exact_amount_source_history_date_currency_on_advertisement_only'
  elif event_date and price_source==a['source'] and a['source'] in sources:obs=event_date;basis='event_record_check_date_not_separate_tariff_receipt'
  else:obs=None;basis='undated'
  if not valid or inactive:state='held_event_date_or_inactive'
  elif past or historical:state='historical_advertised_tariff'
  elif basis in ('currency_conflict_held','invalid_advertisement_date_held'):state='advertised_tariff_conflict_held'
  elif obs is None:state='advertised_tariff_date_unbound'
  else:state='dated_source_bound_advertised_tariff'
  ads.append({'channel':a['channel'],'amount':a['price'],'currency':a['currency'],'source':a['source'],'observedOn':obs,'dateBasis':basis,'state':state,'currentOfferVerified':False})
 avail=e.get('ticketAvailability');av=None;availability='unknown';invalid_av=False
 if avail is not None:
  if isinstance(avail,dict) and avail.get('metric')=='ticket_status' and avail.get('value') in STATUSES and text(avail.get('channel')) and len(avail['channel'])<=120 and not re.search(r'[<>\x00-\x1f]',avail['channel']) and source_ok(avail.get('source')) and avail['source'] in {v for v in (e.get('source'),e.get('ticket')) if source_ok(v)} and stamp(avail.get('checkedAt'),day):
   availability='historical_channel_status' if past else 'held_event_date_or_inactive' if not valid or inactive else avail['value'];av={'channel':avail['channel'],'status':avail['value'],'source':avail['source'],'observedOn':stamp(avail['checkedAt'],day),'scope':'named channel only','currentInventoryVerified':False}
  else:invalid_av=True;availability='invalid_status_held'
 if amount(price):
  if past or historical:price_state='historical_numeric_record'
  elif not valid or inactive:price_state='held_event_date_or_inactive'
  elif not currency(cur):price_state='numeric_currency_unbound'
  elif any(a['state']=='dated_source_bound_advertised_tariff' and a['amount']==price and a['currency']==cur for a in ads):price_state='dated_source_bound_advertised_record'
  elif any(a['state']=='advertised_tariff_date_unbound' and a['amount']==price and a['currency']==cur for a in ads):price_state='advertised_record_date_unbound'
  elif source_ok(e.get('source')) and stamp(e.get('checkedAt'),day) and text(note.strip()):price_state='dated_catalog_price_without_explicit_channel'
  else:price_state='numeric_price_source_or_date_unbound'
 else:price_state='unknown' if price is None else 'invalid_amount_held'
 return {'scope':scope,'eventId':e['id'],'eventDate':date,'eventEndDate':end,'temporalState':time,'inactive':inactive,'numericPriceState':price_state,'priceCurrency':cur if currency(cur) else None,'recordedPrice':price if amount(price) else None,'advertisedTariffs':ads,'historicalPriceObservations':history,'ticketLinkState':'recorded_https_link_not_checkout' if source_ok(e.get('ticket')) else 'unknown_or_invalid','availabilityState':availability,'availabilityObservation':av,'priceConflictHeld':bool(e.get('priceConflict')),'guestListTextUnstructured':bool(GUEST.search(note)),'invalidRecords':{'advertised':invalid_ads,'history':invalid_hist,'availability':int(invalid_av)},'actualCurrentInventory':None,'salesCount':None,'checkoutTotal':None,'commercialRightsVerified':None}
def build_readiness(madrid,world,day):
 if not valid_date(day):raise ValueError('invalid as-of date')
 seen=set();rows=[]
 for scope,d in [('madrid_market',madrid),('world',world)]:
  if not isinstance(d.get('events'),list):raise ValueError('missing event inventory')
  for e in d['events']:
   if not isinstance(e,dict) or not text(e.get('id')) or e['id'] in seen:raise ValueError('invalid or duplicate canonical event ID')
   seen.add(e['id']);rows.append(row(e,day,scope))
 rows.sort(key=lambda r:r['eventId']);ads=[a for r in rows for a in r['advertisedTariffs']];counts=collections.Counter();counts['events']=len(rows);counts['eventsWithDatedSourceBoundAdvertisedTariffs']=sum(any(a['state']=='dated_source_bound_advertised_tariff' for a in r['advertisedTariffs']) for r in rows);counts['historicalPriceObservations']=sum(len(r['historicalPriceObservations']) for r in rows);counts['priceConflictHeld']=sum(r['priceConflictHeld'] for r in rows);counts['guestListTextUnstructured']=sum(r['guestListTextUnstructured'] for r in rows);counts['invalidRecords']=sum(sum(r['invalidRecords'].values()) for r in rows);counts['actualInventoryVerified']=0;counts['checkoutVerified']=0;counts['salesVerified']=0
 return {'schemaVersion':1,'mode':'independent_ticket_readiness','asOf':day,'counts':dict(counts),'numericPriceStates':dict(collections.Counter(r['numericPriceState'] for r in rows)),'availabilityStates':dict(collections.Counter(r['availabilityState'] for r in rows)),'advertisedTariffStates':dict(collections.Counter(a['state'] for a in ads)),'ticketLinkStates':dict(collections.Counter(r['ticketLinkState'] for r in rows)),'rows':rows,'currentStockCoverage':None,'commercialRightsCoverage':None,'salesCoverage':None,'sourceContentReverified':False,'policy':'Stored evidence only. Exact canonical event, explicit amounts/currency/channel and source equality; historical observation or current-dated advertisement is not current stock, price final, sale or entrance guarantee. No network/checkout/automation.'}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--madrid',required=True);p.add_argument('--world',required=True);p.add_argument('--as-of',required=True);p.add_argument('--output',required=True);a=p.parse_args();read=lambda x:json.loads(pathlib.Path(x).read_bytes());d=build_readiness(read(a.madrid),read(a.world),a.as_of);raw=json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();os.umask(0o077)
 with os.fdopen(os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(raw)
 print(json.dumps({k:v for k,v in d.items() if k!='rows'},sort_keys=True))
if __name__=='__main__':main()

"""Read-only AAA gap inventory. No external requests or paid dependencies."""
import json, pathlib, datetime, collections, hashlib
from build_artist_links import build

def audit():
    graph=build()
    gaps=[]
    def add(process, scope, entity, reason):
        key=[process,scope,str(entity),reason]
        gaps.append(dict(id=hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24],process=process,scope=scope,entityId=entity,reason=reason,state="pending"))
    for scope,path in [('madrid','agenda.json'),('world','catalog/world-events.json')]:
        d=json.loads(pathlib.Path(path).read_text())
        for e in d['events']:
            eid=e['id']
            if not e.get('source'): add('Source Intelligence',scope,eid,'missing_source')
            if e.get('status') not in ('cancelado','aplazado','cancelled','postponed') and e.get('hype') is None: add('HYPE Engine',scope,eid,'missing_score')
            if e.get('price') is None: add('Ticket Intelligence',scope,eid,'price_unknown')
            if not e.get('music',{}).get('ids'): add('City Intelligence',scope,eid,'music_unclassified')
            if not e.get('artists') and not e.get('artistIds'): add('Global Artist Intelligence',scope,eid,'credits_unknown')
            if not e.get('promoter'): add('Promoter & Label Intelligence',scope,eid,'promoter_unknown')
            if not e.get('poster'): add('City Intelligence',scope,eid,'poster_unknown')
            # Date alone cannot prove local completion; queue for investigation only.
            if (e.get('endDate') or e['date']) < datetime.date.today().isoformat():
                if (e.get('impact') or {}).get('score') is None: add('IMPACT Engine',scope,eid,'completion_and_evidence_review')
                if not e.get('history') and not e.get('historyStatus'): add('Historical Recovery',scope,eid,'history_unverified')
        for v in d['venues']:
            if v.get('lat') is None or v.get('lon') is None: add('Venue Intelligence',scope,v['id'],'coordinates_unknown')
            if not v.get('address'): add('Venue Intelligence',scope,v['id'],'address_unknown')
        for k in ('radar','promoters','labels','artists'):
            if not d.get(k): add({'radar':'Cultural Radar','artists':'Global Artist Intelligence','promoters':'Promoter & Label Intelligence','labels':'Promoter & Label Intelligence'}[k],scope,k,'empty_collection')
    for r in graph['unresolvedIds']: add('Data Integrity','global',r['eventId'],'missing_artist:'+r['artistId'])
    for r in graph['candidateArtistEvents']: add('Interlink Engine','global',r['eventId'],'identity_review:'+r['name'])
    return dict(schemaVersion=1,mode='read_only_gap_detection',generatedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),graph=graph['stats'],counts=dict(collections.Counter(g['process'] for g in gaps)),gaps=gaps)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
    result=audit();target=pathlib.Path(a.output);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')))
    print(json.dumps(result['counts']))

#!/usr/bin/env python3
"""Validate opt-in venue location timezone derivations only; never event schedules."""
import argparse, hashlib, json, pathlib, re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from public_ingestion import ZONES
from audit_intelligence_gaps import source_ok

POLICY = 'catalog_exact_city_pair_iana_v1'
MAPPING_SHA256 = hashlib.sha256(json.dumps(sorted((c,s,z) for (c,s),z in ZONES.items()),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
LIMITATION = 'Zona geográfica derivada del recinto; no verifica el horario, fecha civil ni celebración del evento.'
PLATFORM_SUFFIXES = ('ra.co','shotgun.live','xceed.me','fourvenues.com','whan.es','feverup.com','partyppl.eu','luma.com','ticketmaster.com','ticketmaster.es')
CITY_TOKENS = {'Madrid':'Madrid','Barcelona':'Barcelona','London':'London','Paris':'Paris','Lisbon':'Lisboa','Amsterdam':'Amsterdam','Miami':'Miami'}
OTHER_MADRID_MUNICIPALITIES = {'Humanes','Torrejón','Alcorcón','Coslada','Leganés','Arganda del Rey','Getafe','Fuenlabrada','Móstoles','Alcobendas','Galapagar','Las Rozas de Madrid','Pozuelo de Alarcón'}

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

# Existing evidence types are exact, not arbitrary domains inferred as official.
ADDRESS_BASES={
    'Dirección textual publicada por recinto o autoridad municipal; no certificación física',
    'Dirección textual publicada por recinto, fuente pública autorizada o autoridad turística',
    'Dirección textual publicada por recinto o fuente municipal/turística',
    'Dirección textual publicada por recinto, institución pública, autoridad turística o entidad colaboradora identificada',
    'Dirección oficial del recinto',
}
# Two legacy address evidence records have a narrower explicit source/note instead of a basis label.
LEGACY_ADDRESS_PROOFS={
    'hangar':('https://hangar48.es/clubbing/nochevieja-by-hangar48/','note','Dirección publicada coincidente. Coordenadas previas aproximadas, no recertificadas.'),
    'es-barcelona-ice-bar-barcelona':('https://icebarcelona.com/como-llegar/','limitation','Calle y número coincidentes; código postal discrepante entre fuentes, omitido.'),
}
# Only operator URLs already recorded beside the municipal exact-address match; no guessed URLs.
MADRID_OPERATOR_PROOFS={
    'todos-santos':'https://www.todossantosclub.com/',
    'houdinni':'https://laissezfairemadrid.com/houdinni-madrid/',
    'clamores':'https://www.salaclamores.com/dance-club',
    'guss':'https://gussclub.com/contacto/',
}

def non_platform_https(url):
    if not source_ok(url): return False
    host=urlsplit(url).hostname or ''
    return not any(host==s or host.endswith('.'+s) for s in PLATFORM_SUFFIXES)

def evidence_for(venue,scope):
    """Returns a supported evidence description using only existing metadata; does not discover locations."""
    address=venue.get('address')
    if not isinstance(address,str) or not address.strip() or venue.get('isCandidate') or venue.get('isPlaceholder'):return None
    if scope=='madrid':
        if venue.get('zone') in OTHER_MADRID_MUNICIPALITIES:return None
        country,city='ES','Madrid'
    elif scope=='world':
        country,city=venue.get('country'),venue.get('city')
    else: return None
    zone=ZONES.get((country,city))
    if not zone:return None
    # Do not silently use Barcelona province instead of its city.
    if city=='Barcelona' and re.search(r'Sant Adri[aà]|08930',address,re.I):return None
    ae=venue.get('addressEvidence')
    if isinstance(ae,dict):
        source=ae.get('source') or ae.get('url')
        legacy=LEGACY_ADDRESS_PROOFS.get(venue.get('id')); legacy_ok=bool(legacy and source==legacy[0] and ae.get(legacy[1])==legacy[2]); evidence_type_ok=ae.get('basis') in ADDRESS_BASES or ae.get('sourceType')=='public operator or official tourism/municipal listing' or legacy_ok
        if evidence_type_ok and non_platform_https(source) and ae.get('checkedAt') and CITY_TOKENS[city].casefold() in address.casefold():
            return {'country':country,'city':city,'zone':zone,'field':'addressEvidence','locationSource':source,'venueSource':source,'locationEvidenceSHA256':digest(ae)}
    ge=venue.get('coordinateEvidence')
    if scope=='madrid' and isinstance(ge,dict):
        src=ge.get('source');operator=ge.get('catalogSource');authority=ge.get('sourceAuthority');matched=ge.get('matchedAddress')
        if source_ok(src) and ge.get('checkedAt') and isinstance(matched,str) and re.search(r',\s*(?:\d{5}\s+)?Madrid\s*$',matched,re.I):
            if authority=='IGN/CNIG CartoCiudad' and ge.get('municipalityCode')=='28079' and MADRID_OPERATOR_PROOFS.get(venue.get('id'))==operator and non_platform_https(operator):
                return {'country':country,'city':city,'zone':zone,'field':'coordinateEvidence','locationSource':src,'venueSource':operator,'locationEvidenceSHA256':digest(ge)}
            if authority=='Ayuntamiento de Madrid, ficha pública del recinto' and ge.get('municipalityCode')=='28079' and urlsplit(src).hostname=='www.madrid.es' and non_platform_https(src):
                return {'country':country,'city':city,'zone':zone,'field':'coordinateEvidence','locationSource':src,'venueSource':src,'locationEvidenceSHA256':digest(ge)}
    return None

def validate_venue(v,scope):
    has_zone='venueTimeZone' in v; has_evidence='venueTimeZoneEvidence' in v
    if not has_zone and not has_evidence:return False
    assert has_zone and has_evidence, 'incomplete derived zone metadata: '+v['id']
    expected=evidence_for(v,scope); ev=v['venueTimeZoneEvidence']
    assert expected is not None and isinstance(ev,dict), 'missing exact venue location basis: '+v['id']
    assert v['venueTimeZone']==expected['zone'], 'zone does not match local city-pair policy: '+v['id']
    ZoneInfo(v['venueTimeZone'])
    assert ev.get('policy')==POLICY and ev.get('mappingSHA256')==MAPPING_SHA256 and ev.get('status')=='derived_location_only' and ev.get('venueId')==v['id'] and ev.get('address')==v['address'], 'stale or invalid derivation: '+v['id']
    assert all(ev.get(k)==value for k,value in expected.items()), 'source/evidence mismatch: '+v['id']
    assert ev.get('limitation')==LIMITATION and isinstance(ev.get('tzdataVersion'),str) and ev['tzdataVersion'].strip() and isinstance(ev.get('derivedAt'),str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',ev['derivedAt']), 'missing explicit derivation limitation/version: '+v['id']
    return True

def validate_catalogs(root):
    results={}
    for scope,p in [('madrid','agenda.json'),('world','catalog/world-events.json')]:
        data=json.loads((root/p).read_text()); derived={v['id']:v['venueTimeZone'] for v in data['venues'] if validate_venue(v,scope)}; ids=set(derived)
        for e in data['events']:
            vid=e.get('venueId') or e.get('venue')
            if vid in derived and e.get('timeZone'):
                assert e['timeZone']==derived[vid], 'existing event timezone contradicts venue derivation: '+e['id']
        results[scope]={'venues':len(ids),'eventsWithoutEventTimezone':sum(not e.get('timeZone') and (e.get('venueId') or e.get('venue')) in ids for e in data['events'])}
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=p.parse_args();print(json.dumps(validate_catalogs(a.root),ensure_ascii=False))

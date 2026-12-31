#!/usr/bin/env python3
"""Isolated corrupt-artifact cases; never modifies the input artifact."""
import importlib.util, json, pathlib, shutil, sys, tempfile
sys.dont_write_bytecode=True
path=pathlib.Path(__file__).with_name('test-p6-release-artifact.py')
spec=importlib.util.spec_from_file_location('release_audit',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
source=pathlib.Path(sys.argv[1]).resolve()
def mutate_json(root,rel,fn):
    p=root/rel;d=json.loads(p.read_bytes());fn(d);p.write_text(json.dumps(d,ensure_ascii=False))
def test(label,check,fn):
    with tempfile.TemporaryDirectory(prefix='aaa-p6-fixture-') as tmp:
        root=pathlib.Path(tmp)/'site';shutil.copytree(source,root)
        fn(root);checks=module.audit(root)['checks']
        assert checks[check] is False,(label,check)
        print('PASS negative fixture: '+label)

test('duplicate event ID','unique_global_event_ids',lambda r:mutate_json(r,'agenda.json',lambda d:d['events'].append(dict(d['events'][0]))))
test('dangling Madrid venue','madrid_venue_references',lambda r:mutate_json(r,'agenda.json',lambda d:d['events'][0].update(venue='synthetic-missing')))
test('world city identity mismatch','world_venue_city_country_references',lambda r:mutate_json(r,'catalog/world-events.json',lambda d:d['events'][0].update(city='synthetic-missing')))
test('dangling graph artist','graph_link_profile_if_present',lambda r:mutate_json(r,'catalog/artist-links.json',lambda d:d['artistEvents'][0].update(artistId='synthetic-missing')))
test('unverified alias group','graph_alias_groups_evidence_exact',lambda r:mutate_json(r,'catalog/artist-identity-crosswalk.json',lambda d:d['groups'][0].update(evidence=[])))
test('incorrect aggregate queue count','intelligence_queue_counts_exact',lambda r:mutate_json(r,'catalog/intelligence-gaps.json',lambda d:d['counts'].update({'HYPE Engine':999999})))
test('open robots policy','local_artifact_robots_deny_indexing',lambda r:(r/'robots.txt').write_text('User-agent: *\nAllow: /\n'))
test('missing relative anchor','literal_relative_html_refs_exist',lambda r:(r/'index.html').write_text((r/'index.html').read_text()+'<a href="missing-synthetic-route.html">bad</a>'))
test('unsafe ticket URL','literal_ticket_link_syntax',lambda r:mutate_json(r,'agenda.json',lambda d:d['events'][0].update(ticket='http://synthetic.invalid/')))
test('out-of-range score','top_level_numeric_scores_in_bounds',lambda r:mutate_json(r,'agenda.json',lambda d:d['events'][0].update(hype=101)))
test('stale embedded fallback','embedded_agenda_exact',lambda r:mutate_json(r,'agenda.json',lambda d:d.update(synthetic_parity_marker=True)))
test('stale inline CSP hash','index_inline_csp_exact',lambda r:(r/'index.html').write_text((r/'index.html').read_text().replace(';</script>',' ;</script>',1)))
print('12/12 independent negative-fixture assertions passed')

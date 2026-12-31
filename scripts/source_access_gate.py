#!/usr/bin/env python3
"""Local fail-closed eligibility check. No network, no license inference, no positive registry yet."""
import argparse,datetime as dt,hashlib,json,re
from urllib.parse import urlsplit
from source_robots_guard import evaluate as robots_evaluate,target
RA_HOSTS={'ra.co','es.ra.co','fr.ra.co','it.ra.co','nl.ra.co','de.ra.co','pt.ra.co'}
RA_POLICY={'url':'https://ra.co/terms','reviewedAt':'2026-12-31','sections':['4.4(a)','4.4(f)','7.2'],'state':'written_permission_required_for_automated_access_or_commercial_extraction; personal_noncommercial_use_limit','observationScope':'public terms read via standard web search; no written authorization reviewed'}
def evaluate(url,*,now=None,robots=None,robots_url=None,robots_checked_at=None,user_agent='AAAResearch/1.0'):
 now=now or dt.datetime.now(dt.timezone.utc); reasons=[];policy=None;host=None;r={'state':'unverified','sha256':None,'reason':'no exact current origin robots evidence'}
 try:
  if not isinstance(url,str) or len(url)>4096 or any(c.isspace() or ord(c)<32 for c in url):raise ValueError('invalid URL')
  u=urlsplit(url);host=u.hostname
  if u.scheme!='https' or not host or u.username is not None or u.password is not None or u.port is not None or u.fragment or not re.fullmatch(r'[a-z0-9.-]+',host) or '.' not in host or u.netloc!=host:raise ValueError('unsafe origin')
  path=target((u.path or '/')+('?' +u.query if u.query else ''))
  if host in RA_HOSTS:policy=RA_POLICY.copy();reasons.append('RA_WRITTEN_PERMISSION_REQUIRED')
  else:reasons.append('SOURCE_RIGHTS_UNVERIFIED')
  if robots is not None:
   try:
    checked=dt.datetime.fromisoformat(robots_checked_at)
    if checked.tzinfo is None or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=24):raise ValueError('stale, future or timezone-less robots observation')
    if robots_url!='https://'+host+'/robots.txt':raise ValueError('robots origin mismatch')
    q=robots_evaluate(robots,path,user_agent);r={'state':'no_applicable_deny' if q['allowed'] else 'denied','sha256':hashlib.sha256(robots).hexdigest(),'reason':q['reason'],'crawlDelay':q['crawlDelay'],'checkedAt':checked.isoformat()}
   except (ValueError,TypeError,UnicodeError) as ex:r={'state':'unverified','sha256':None,'reason':str(ex)}
 except (ValueError,TypeError):reasons.append('INVALID_OR_UNSUPPORTED_URL')
 if r['state']=='unverified':reasons.append('ROBOTS_UNVERIFIED')
 elif r['state']=='denied':reasons.append('ROBOTS_DENIED')
 # This release has no reviewed positive permission records. Even robots allow is not a license.
 return {'schemaVersion':1,'url':url if isinstance(url,str) else None,'origin':host,'eligible':False,'mode':'commercial_source_ingestion','reasons':sorted(set(reasons)),'policy':policy,'robots':r,'writtenPermissionVerified':False,'dataReuseRightsVerified':False,'networkRequests':0,'nextAction':'Obtain and independently verify explicit provider permission/data reuse scope before enabling a separately reviewed source adapter.'}
def require_ingestion_authorized(claims):
 if not isinstance(claims,list) or not claims:raise ValueError('nonempty rights-reviewed source claims required')
 for c in claims:
  if not isinstance(c,dict):raise ValueError('invalid source claim')
  result=evaluate(c.get('source'))
  if not result['eligible']:raise ValueError('source access denied: '+','.join(result['reasons']))
 return True
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('url');a=p.parse_args();d=evaluate(a.url);print(json.dumps(d,sort_keys=True));raise SystemExit(0 if d['eligible'] else 2)

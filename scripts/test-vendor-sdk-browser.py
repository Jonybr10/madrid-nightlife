from pathlib import Path
import tempfile,subprocess,threading,http.server,socketserver,functools,re,json,base64,os
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/"vendor/manifest.json").read_text())
mock="""(async()=>{
const mark=(s)=>document.body.setAttribute('data-result',s);
try{
  if(typeof window.supabase?.createClient!=='function')throw Error('missing_sdk');
  if(typeof window.AAAPrivateTransport?.create!=='function')throw Error('missing_transport');
  const target='https://fixture.invalid', calls=[];
  const transport=window.AAAPrivateTransport.create(target,{fetcher:async(input,init)=>{
   const u=new URL(typeof input==='string'?input:input.url||input.href);
   if(u.origin!==target||init.cache!=='no-store'||init.redirect!=='error')throw Error('transport_policy');
   calls.push(u.pathname);
   const payload=u.pathname.includes('/rpc/')?{ok:true}:[{id:'fixture'}];
   return new Response(JSON.stringify(payload),{status:200,headers:{'Content-Type':'application/json'}});
  }});
  let c=window.supabase.createClient(target,'sb_publishable_synthetic_only',{global:{fetch:transport.request},auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false}});
  const session=await c.auth.getSession();
  if(session.error||session.data.session!==null)throw Error('unexpected_session');
  const result=await c.from('aaa_fixture').select('id').eq('id','fixture');
  if(result.error||result.data[0]?.id!=='fixture')throw Error('select');
  const rpc=await c.rpc('aaa_fixture_rpc',{p_fixture:true});
  if(rpc.error||rpc.data.ok!==true)throw Error('rpc');
  if(calls.length!==2||calls[0]!=='/rest/v1/aaa_fixture'||calls[1]!=='/rest/v1/rpc/aaa_fixture_rpc')throw Error('unexpected_calls');
  mark('PASS');
}catch(e){mark('FAIL-'+e.message.replace(/[^a-zA-Z0-9_-]/g,'').slice(0,50));}
})()"""
proof="document.body.setAttribute('data-result',typeof window.supabase?.createClient==='function'?'FAIL':'PASS')"
class H(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  if self.path in ("/sdk-proof.html","/sdk-tamper.html"):
   tamper=self.path.endswith("tamper.html")
   n="sdk-altered.js" if tamper else "supabase-sdk-2.89.0.js"
   script="verify-absence.js" if tamper else "sdk-proof.js"
   b=('<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'self\'; connect-src \'none\'"><body data-result="pending"><script src="private-transport.js"></script><script src="'+n+'" integrity="'+manifest["sri"]+'"></script><script src="'+script+'"></script></body>').encode()
   content="text/html"
  elif self.path=="/sdk-proof.js":b=mock.encode();content="application/javascript"
  elif self.path=="/verify-absence.js":b=proof.encode();content="application/javascript"
  elif self.path=="/sdk-altered.js":b=(root/"supabase-sdk-2.89.0.js").read_bytes()+b"\n/* synthetic tamper */";content="application/javascript"
  else:return super().do_GET()
  self.send_response(200);self.send_header("Content-Type",content);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
with socketserver.TCPServer(("127.0.0.1",0),functools.partial(H,directory=str(root))) as server:
 threading.Thread(target=server.serve_forever,daemon=True).start()
 with tempfile.TemporaryDirectory(prefix="aaa-vendor-chrome-") as profile:
  chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
  args=[chrome,"--headless=new","--disable-gpu","--disable-background-networking","--disable-component-update","--disable-sync","--no-first-run","--no-default-browser-check","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1","--user-data-dir="+profile,"--virtual-time-budget=3000","--dump-dom"]
  for route in ["sdk-proof.html","sdk-tamper.html","account.html"]:
   proc=subprocess.run(args+[f"http://127.0.0.1:{server.server_address[1]}/{route}"],capture_output=True,timeout=25)
   body=proc.stdout.decode("utf-8","replace")
   assert proc.returncode==0
   if route=="account.html":
    assert "Preactivación · sin recopilación de datos." in body
    print(route,"PASS: local SDK SRI and startup, identity still disabled",flush=True)
   else:
    result=re.findall(r'<body[^>]*data-result="([^"]+)"',body)
    print(route,result,flush=True)
    assert result==["PASS"]
 server.shutdown()
print("3/3 browser tests PASS, all synthetic traffic intercepted by private transport, no auth, CDN or real API calls")
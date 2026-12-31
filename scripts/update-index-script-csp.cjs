"use strict";
// Update only the public index's exact inline-script CSP hashes; no remote
// fetches or expanded origin list. Run after intentional inline code changes.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),assert=require("node:assert/strict");
let root=path.join(__dirname,".."),check=false,hasRoot=false;
const args=process.argv.slice(2);for(let i=0;i<args.length;i++){if(args[i]==="--root"&&!hasRoot&&args[i+1]&&!args[i+1].startsWith("--")){root=path.resolve(args[++i]);hasRoot=true}else if(args[i]==="--check"&&!check){check=true}else throw Error("usage: node scripts/update-index-script-csp.cjs [--root DIRECTORY] [--check]")}
assert(fs.existsSync(path.join(root,"agenda.json")),"Require catalog root");
const file=path.join(root,"index.html");
const source=fs.readFileSync(file,"utf8");
const parts=[...source.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)];
assert(parts.length>0);
for(const p of parts){const src=p[1].match(/\bsrc\s*=\s*["']([^"']+)["']/i);if(src)assert(!/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(src[1]),"Unexpected top-level external script")}
const hashes=parts.filter(p=>!(/\bsrc\s*=/i.test(p[1]))).map(p=>"'sha256-"+crypto.createHash("sha256").update(p[2]).digest("base64")+"'");
assert(hashes.length>0);
const meta='<meta http-equiv="Content-Security-Policy" content="script-src \'self\' '+hashes.join(" ")+"; script-src-attr 'none'; frame-src https://open.spotify.com https://www.youtube-nocookie.com; object-src 'none'; base-uri 'none'"+'">';
const prior=/<meta\b[^>]*http-equiv=["']Content-Security-Policy["'][^>]*content="[^"]*"[^>]*>/i;
let result;
if(prior.test(source)){result=source.replace(prior,meta)}
else{assert(source.includes('<meta charset="utf-8">'));result=source.replace('<meta charset="utf-8">','<meta charset="utf-8">'+meta)}
if(check)assert.equal(result,source,"Stale index CSP hashes");else if(result!==source)fs.writeFileSync(file,result);
console.log("Index CSP: "+hashes.length+" exact inline hashes, no top-level external script origin");

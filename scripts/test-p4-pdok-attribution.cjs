"use strict";
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=process.argv[2]||path.join(__dirname,'..'),html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ctx=vm.createContext({URL,esc,hasMapCoordinates:v=>Number.isFinite(v.lat)&&Number.isFinite(v.lon)});
function slice(a,b){const p=html.indexOf(a),q=html.indexOf(b,p);assert(p>=0&&q>p,a);vm.runInContext(html.slice(p,q),ctx)}
slice('function ticketPriceSource(','function ticketReference(');slice('function venueCoordinateStatus(','function venueTimeZoneStatus(');
const rows=JSON.parse(fs.readFileSync(path.join(root,'catalog/world-events.json'))).venues;
const licensed=rows.filter(v=>v.coordinates?.attribution==='Kadaster (PDOK) · PDOK Location API');assert.ok(licensed.length>=2);
for(const v of licensed){const x=ctx.venueCoordinateAttribution(v);assert.match(x,/Kadaster \(PDOK\)/);assert.match(x,/CC BY 4.0/);assert.match(x,/no verifica la entrada/);assert.match(x,/asociad/);assert.ok(x.includes(esc(v.coordinates.source)));assert.ok(x.includes('https://creativecommons.org/licenses/by/4.0/'))}
assert.ok(ctx.mapCoordinateAttribution(licensed));assert.equal(ctx.mapCoordinateAttribution([]),'');
const v=licensed[0],patched=(x)=>({...v,coordinates:{...v.coordinates,...x}});
for(const invalid of [{source:'https://evil.example/x'}, {source:'https://api.pdok.nl/bzk/locatieserver/free'}, {licenseURL:'https://evil.example/'},{attribution:'other'}, {lat:v.lat+1}, {venueAddressSource:'https://wrong.example/'}, {source:'javascript:alert(1)'}])assert.equal(ctx.venueCoordinateAttribution(patched(invalid)),'');
assert.equal(ctx.venueCoordinateAttribution({...v,coordinates:null}),'');
assert.ok(html.includes('venueCoordinateAttribution(v)+'));assert.ok(html.includes('$("mapcoordinatecredit").innerHTML=mapCoordinateAttribution(visible)'));
console.log('PASS PDOK attribution: exact public source, licence, adaptation, postal point not entrance, map scope and invalid cases');

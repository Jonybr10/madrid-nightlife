const {test}=require('node:test');
const assert=require('node:assert/strict');
const computeHype=require('../hype-engine.js');
const fixture={events:[],venues:[],hypeModel:{version:'2.0.1',asOf:'2026-12-23',artistEditorial:[],weights:{art:20,demand:25,social:20,significance:20,trend:15},bands:[{min:0,label:'Bajo'}]}};
const obs={date:'2026-12-22',source:'https://example.test/fixture',stage:'pre-evento',metric:'sales_ratio',scope:'event_total',value:25,denominator:100};
const e={id:'fixture',date:'2026-12-25',title:'Fixture',artists:[]};
const score=(observations,extra={})=>computeHype({...e,...extra,hypeObservations:observations},fixture);
function denied(o){const m=score([o]);assert.equal(m.components.demand.measured,false);assert.equal(m.measuredCoverage,0)}
test('valid synthetic ratio is measurable',()=>{let m=score([obs]);assert.equal(m.components.demand.score,25);assert.equal(m.components.demand.measured,true);assert.equal(m.measuredCoverage,25)});
for(const [name,patch] of Object.entries({
 'malformed date':{date:'2026-12-2'},'impossible date':{date:'2026-11-31'},'after snapshot':{date:'2026-12-24'},'post-event':{stage:'post-evento'},'non URL':{source:'verified'},'script URL':{source:'javascript:alert(1)'},'http not HTTPS':{source:'http://example.test/'},'credentials URL':{source:'https://user:pass@example.test/'},'local URL':{source:'https://localhost/'},'blank URL':{source:' '},'zero denominator':{denominator:0},'invalid ratio':{value:101},'tier only':{scope:'tier'},'numeric string':{value:'25'}
}))test(name+' rejected',()=>denied({...obs,...patch}));
test('invalid cohort count or identifier rejected',()=>{for(const patch of [{cohortSize:10.1},{cohortSize:9},{cohortSize:'10'},{cohortId:' '},{cohortId:99}])denied({...obs,metric:'interest_percentile',cohortSize:10,cohortId:'fixture',...patch})});
test('valid synthetic interest is measurable',()=>assert.equal(score([{...obs,metric:'interest_percentile',cohortSize:10,cohortId:'fixture'}]).components.demand.measured,true));
test('malformed observation list safely returns neutral',()=>assert.equal(score({}).measuredCoverage,0));
test('legacy signal remains editorial only',()=>{const m=score([],{signal:'reported'});assert.equal(m.components.demand.score,65);assert.equal(m.components.demand.measured,false);assert.equal(m.measuredCoverage,0)});
test('trend requires comparable sources and distinct dates',()=>{let a={...obs,date:'2026-12-21',value:15};assert.equal(score([a,obs]).components.trend.measured,true);assert.equal(score([{...a,source:'invalid'},obs]).components.trend.measured,false)});
test('inactive states normalize consistently across languages and whitespace',()=>{for(const status of [' CANCELLED ','postponed','Cancelado',' APLAZADO '])assert.equal(score([],{status}).state,'inactive')});
test('inactive past editions do not inflate editorial significance',()=>{const current={...e,promoter:'Fixture Promoter',seriesId:'series'};const prior={...current,id:'old',date:'2026-12-01',status:' CANCELLED '};const d={...fixture,events:[prior]};assert.equal(computeHype(current,d).components.significance.score,computeHype(current,fixture).components.significance.score)});

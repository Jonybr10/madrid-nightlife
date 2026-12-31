"""Offline cross-language score evidence regression; no network."""
import copy,json,subprocess,unittest
from audit_intelligence_gaps import measured_score
day='2026-12-11'
event={'id':'e','date':'2026-12-10','history':{'status':'held','source':'https://example.test/recap','checkedAt':day}}
def component(k,n,d):
    return {'score':80,'basis':'measured_ratio','observation':{'eventId':'e','kind':'post_event_measurement','source':'https://example.test/report','publishedAt':day,'checkedAt':day,'note':'Synthetic fixture','dimension':k,'numerator':n,'denominator':d,'scope':'event_total','comparable':True}}
event['impact']={'score':80,'coverage':65,'components':{'sales': component('sales',80,100),'attendance': component('attendance',80,100),'reception': component('reception',8,10)}}
class Regression(unittest.TestCase):
    def test_parity(self):
        cases=[(event,80)]
        for patch in [{'denominator':0},{'numerator':101},{'scope':'unknown'},{'comparable':False},{'eventId':'other'},{'publishedAt':'2026-12-10'},{'checkedAt':'2026-12-12'},{'source':'https://localhost/'},{'note':''},{'numerator':True}]:
            e=copy.deepcopy(event);e['impact']['components']['sales']['observation'].update(patch);cases.append((e,None))
        for patch in [{'score':0},{'coverage':66},{'components':[]},{'components':{'sales':component('sales',80,100)}}]:
            e=copy.deepcopy(event);e['impact'].update(patch);cases.append((e,None))
        e=copy.deepcopy(event);del e['history'];cases.append((e,None))
        cases.append(({**event,'status':' APLAZADO '},None))
        expected=[x[1] for x in cases]
        self.assertEqual([measured_score(x[0],day) for x in cases],expected)
        script='const {measuredScore}=require("./scripts/impact_schedule.js");let s="";process.stdin.on("data",v=>s+=v);process.stdin.on("end",()=>console.log(JSON.stringify(JSON.parse(s).map(e=>measuredScore(e,"2026-12-11")))));'
        actual=json.loads(subprocess.check_output(['node','-e',script],input=json.dumps([x[0] for x in cases]).encode()))
        self.assertEqual(actual,expected)
        print(f'{len(cases)} JS/Python evidence parity cases')
if __name__=='__main__':unittest.main()

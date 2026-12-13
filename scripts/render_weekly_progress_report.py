#!/usr/bin/env python3
"""A3 comparison supplement: carried reference radar + explicit evidence movement."""
import argparse,copy,json
from datetime import date
from pathlib import Path
from render_weekly_harness_report import Report,ROOT,W,H,INK,MUTED,TEAL,RED,load,sha,validate,wrap,stringWidth

class ProgressReport(Report):
 def header(self,page):
  self.text(32,34,'HARNESS WEEKLY PROGRESS',23,INK,True)
  before=date.fromisoformat(self.prior["cutoff"]).strftime("%d %b");now=date.fromisoformat(self.d["cutoff"]).strftime("%d %b %Y")
  self.text(32,53,f"{self.d['report_id']} | {before} -> {now} | comparison with {self.prior['report_id']} | source {self.d['product_revision']}",9,MUTED)
  self.text(32,69,'Eight dimensions. Evidence progress is separated from score changes. Persistence excluded from this report.',8,MUTED)
  series=self.d['profiles']+[dict(name='hrns prior (same)',color='#8A99A4',dash=[4,3],marker='circle')]
  for i,p in enumerate(series):
   x=727+(i%3)*143;y=22+(i//3)*18
   self.line(x,y,x+20,y,p['color'],1.8,p.get('dash',[]));self.marker(x+10,y,p,2.2)
   self.text(x+27,y+3,p['name'],8.8,p['color'],True)
  self.text(727,62,'Reference only: 1-5 | M historical measurement | D design | - unscored',7.4,MUTED)
  self.line(32,80,W-32,80)
 def page_one(self):
  self.header(1)
  self.text(32,105,'REFERENCE RADAR - NO COMPARABLE RESCORE',11,INK,True)
  prior=copy.deepcopy(self.prior['profiles'][0]);prior.update(name='hrns prior',color='#8A99A4',dash=[4,3])
  self.radar(244,281,138,[prior]+self.d['profiles'][1:]+self.d['profiles'][:1])
  self.para(32,465,'The hrns reference and prior-week shapes coincide. New tests changed the evidence, not the validated comparative score.',416,8,MUTED,10)
  self.text(32,500,'ALL 40 REFERENCE CELLS HELD - NOT RETESTED',9.5,INK,True)
  widths=[99]+[63.4]*5;xs=[32]
  for width in widths[:-1]:xs.append(xs[-1]+width)
  self.rect(32,508,416,17)
  for x,label in zip(xs,['Dimension']+[p['name'] for p in self.d['profiles']]):self.text(x+4,520,label,7.1,INK,True)
  for i,axis in enumerate(self.r['axes']):
   y=525+i*14
   if i%2==0:self.rect(32,y,416,14)
   self.text(36,y+10,axis['label'],7.3)
   for j,p in enumerate(self.d['profiles']):
    r=p['ratings'][axis['id']];value='-' if r['value'] is None else f"{r['value']} {r['basis']}"
    self.text(xs[j+1]+4,y+10,value,7.6,p['color'],p['name']=='hrns')
  self.para(32,651,'Held does not mean no progress. These are the editorial ratings from the prior report, including their missing cells. They are not current validated ranks.',416,7.5,MUTED,9.5)
  self.text(32,687,'WHAT CHANGED SINCE THE LAST REPORT',10,INK,True)
  y=707
  for text in self.d['progress_highlights']:
   y+=self.para(32,y,text,416,8.6,INK,11)+7
  assert y<790,('highlights overflow',y)
  self.para(32,797,'No new inference was run for this report. Useful long-term persistence remains a product requirement outside this chart.',416,6.9,MUTED,8)
  gx=482;gap=14;cw=(W-32-gx-gap)/2;ch=167
  for i,axis in enumerate(self.r['axes']):
   x=gx+(i%2)*(cw+gap);y=99+(i//2)*(ch+9);item=self.d['dimension_reviews'][axis['id']]
   self.rect(x,y,cw,ch)
   self.text(x+12,y+20,axis['label'].upper(),11,INK,True)
   self.text(x+12,y+35,item['status'],7.3,TEAL,True)
   for offset,key,label,size,leading,maxlines,bold in [(51,'baseline','THEN: ',7.8,10,2,False),(78,'indicator','NOW: ',8.6,10.7,3,True),(113,'comment','',7.6,9.5,2,False),(143,'next','NEXT: ',7,8.5,2,False)]:
    text=label+item[key];rows=wrap(text,cw-24,size,'Helvetica-Bold' if bold else 'Helvetica')
    assert len(rows)<=maxlines,('card overflow',axis['id'],key,rows)
    self.para(x+12,y+offset,text,cw-24,size,INK if key!='next' else MUTED,leading,bold)
   sx=x+12
   for ref in item['sources']:
    label=self.d['sources'][ref]['label'];self.source_link(sx,y+ch-7,label,ref,6.3)
    sx+=stringWidth(label,'Helvetica',6.3)+12
   assert sx<x+cw,('card sources overflow',axis['id'])
  self.footer(1);self.c.showPage()
 def page_two(self):
  self.header(2)
  self.text(32,102,'EVIDENCE LEDGER - BEFORE / NOW / WHAT CAN BE CONCLUDED',11,INK,True)
  self.text(32,117,'Each row keeps its own task, date and qualification level. New cohorts are not numerical week-on-week improvements.',8,MUTED)
  widths=[95,185,335,W-64-95-185-335-130,130];xs=[32]
  for width in widths[:-1]:xs.append(xs[-1]+width)
  y=130;self.rect(32,y,W-64,23,INK)
  for x,label in zip(xs,['Dimension / date','Last report ('+self.prior['cutoff']+')','Evidence available now ('+self.d['cutoff']+')','Interpretation / remaining gate','Open evidence']):self.text(x+5,y+15,label,7.8,'#FFFFFF',True)
  y+=23
  for i,e in enumerate(self.d['evidence']):
   vals=[e['axis'],e['baseline'],e['result'],e['limit']]
   blocks=[wrap(v,w-10,8.3) for v,w in zip(vals,widths)]
   links=sum(len(wrap(self.d['sources'][ref]['label'],widths[-1]-10,7.2)) for ref in e['sources'])
   rh=max(max(map(len,blocks)),links)*10.4+10
   if i%2==0:self.rect(32,y,W-64,rh)
   for x,w,value in zip(xs,widths,vals):self.para(x+5,y+11,value,w-10,8.3,INK,10.4)
   offset=0
   for ref in e['sources']:
    for label in wrap(self.d['sources'][ref]['label'],widths[-1]-10,7.2):
     self.source_link(xs[-1]+5,y+11+offset,label,ref,7.2);offset+=9.4
   y+=rh
  y+=17
  self.text(32,y,'HOW TO READ THIS COMPARISON',10,INK,True);y+=16
  y+=self.para(32,y,'Scores: all 40 reference cells are carried, including missing values. No score gain is asserted. Fair deltas require the same task, model, host, authority, total parent/child budget and rubric. Accept the whole task before comparing tokens or elapsed time; keep failures, unknown usage and unexercised trials. Prototype tests and unsafe sync omission do not establish product performance.',W-64,8.2,INK,10.5)+11
  y+=self.para(32,y,'Cost: no new inference for report generation. Across the five graph observations: 262,378 known tokens + 69,632 unresolved reservation; these are separate quantities, not a reconciled weekly total or invoice. The earlier pilot retains its own failed work and unknown usage. No historical verdict is rewritten.',W-64,8.2,MUTED,10.5)+10
  self.source_link(32,y,'Prior report / '+self.prior['cutoff'], 'BASE',7.6)
  self.source_link(225,y,'Fair comparison method / unchanged', 'METHOD',7.6)
  self.text(W-32,y,'New complete benchmark or ranking: not established',7.6,RED,False,'right')
  assert y<800,('ledger overflow',y)
  self.footer(2);self.c.showPage()

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--snapshot',type=Path,required=True);parser.add_argument('--previous',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 data=load(args.snapshot);prior=load(args.previous);rubric=load(args.snapshot.parent/data['rubric'])
 validate(data,rubric);validate(prior,load(args.previous.parent/prior['rubric']))
 assert data['profile_policy']=='carry_historical_reference_no_rescore'
 assert data['profiles']==prior['profiles'],'A new score needs a separate calibrated comparison, not this progress renderer'
 args.output.parent.mkdir(parents=True,exist_ok=True)
 ProgressReport(args.output,data,rubric,prior,sha(args.snapshot)).save()
 print(json.dumps({'output':str(args.output),'pages':2,'prior':prior['report_id'],'all_40_reference_cells_held':True,'new_model_requests':0},indent=2))
if __name__=='__main__':main()

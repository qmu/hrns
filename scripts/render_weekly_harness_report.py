#!/usr/bin/env python3
"""Render versioned A3 review snapshots. Evaluation documentation, never product runtime."""
from __future__ import annotations
import argparse,datetime as dt,hashlib,json,math,re,subprocess
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor,Color,white
from reportlab.lib.pagesizes import A3,landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
ROOT=Path(__file__).resolve().parents[1]
W,H=landscape(A3)
INK='#22394A';MUTED='#677B89';LINE='#DCE5EB';BG='#F4F7F9';TEAL='#008A82';RED='#B85755'
def load(path):
 with Path(path).open() as f:return json.load(f)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def previous_week(week):
 y,w=map(int,week.split('-W'));d=dt.date.fromisocalendar(y,w,1)-dt.timedelta(days=7);v=d.isocalendar();return f'{v.year}-W{v.week:02d}'
def validate(data,rubric,verify_sources=True):
 assert data['schema_version']==1 and data['rubric_id']==rubric['id']
 assert data['persistence_excluded'] and rubric['persistence_excluded']
 assert re.fullmatch(r'\d{4}-W\d{2}',data['report_id'])
 date=dt.date.fromisoformat(data['cutoff']);iso=date.isocalendar();assert data['report_id']==f'{iso.year}-W{iso.week:02d}'
 axes=[a['id'] for a in rubric['axes']];assert len(axes)==8 and len(set(axes))==8 and 'persistence' not in axes
 assert [p['name'] for p in data['profiles']]==['hrns','Pi','OpenCode','Codex','Claude Code']
 for p in data['profiles']:
  assert set(p['ratings'])==set(axes)
  for r in p['ratings'].values():
   v=r['value'];assert v is None or (type(v) is int and 1<=v<=5)
   assert (r['basis'] in ['M','D']) if v is not None else r['basis'] is None
   assert r['comparison_key'] and r['sources'] and all(s in data['sources'] for s in r['sources'])
 if 'dimension_reviews' in data:
  assert set(data['dimension_reviews'])==set(axes)
  for item in data['dimension_reviews'].values():
   assert all(item.get(k) for k in ('indicator','comment','next','sources'))
   assert all(ref in data['sources'] for ref in item['sources'])
  for profile in data['profiles']:
   for axis,rating in profile['ratings'].items():
    if rating['value'] is None:assert data['unrated_reasons'][profile['name']][axis]
 ids=[e['id'] for e in data['evidence']];assert len(ids)==len(set(ids))
 for e in data['evidence']:assert e['sources'] and all(s in data['sources'] for s in e['sources'])
 if verify_sources:
  for source in data['sources'].values():
   if source['kind']!='repo':continue
   path=Path(source['path']);revision=source['revision']
   assert not path.is_absolute() and '..' not in path.parts and re.fullmatch('[0-9a-f]{7,40}',revision)
   raw=subprocess.check_output(['git','show',revision+':'+path.as_posix()],cwd=ROOT,timeout=10)
   assert hashlib.sha256(raw).hexdigest()==source['sha256'],path
 return axes
def delta(current,prior,same_rubric):
 if prior is None:return 'BASE'
 if current['value'] is None or prior['value'] is None:return 'N/A'
 if not same_rubric or current['comparison_key']!=prior['comparison_key'] or current['basis']!=prior['basis']:return 'N/C'
 n=current['value']-prior['value'];return f'{n:+d}' if n else '0'
def wrap(s,width,size,font='Helvetica'):
 words=str(s).split();lines=[];row=''
 for word in words:
  trial=(row+' '+word).strip()
  if row and stringWidth(trial,font,size)>width:lines.append(row);row=word
  else:row=trial
 if row:lines.append(row)
 return lines
class Report:
 def __init__(self,out,data,rubric,prior,snapshot_hash):
  self.c=canvas.Canvas(str(out),pagesize=(W,H),invariant=1);self.d=data;self.r=rubric;self.prior=prior;self.hash=snapshot_hash
  self.c.setTitle('Harness Weekly Review - '+data['report_id']);self.c.setAuthor('hrns project')
 def text(self,x,y,s,size=9,color=INK,bold=False,align='left'):
  c=self.c;c.setFillColor(HexColor(color));c.setFont('Helvetica-Bold' if bold else 'Helvetica',size)
  fn=c.drawRightString if align=='right' else c.drawCentredString if align=='center' else c.drawString;fn(x,H-y,str(s))
 def line(self,x,y,x2,y2,color=LINE,width=.7,dash=()):
  c=self.c;c.setStrokeColor(HexColor(color));c.setLineWidth(width);c.setDash(dash);c.line(x,H-y,x2,H-y2);c.setDash([])
 def rect(self,x,y,w,h,color=BG):
  self.c.setFillColor(HexColor(color));self.c.roundRect(x,H-y-h,w,h,4,fill=1,stroke=0)
 def para(self,x,y,s,width,size=8.3,color=MUTED,leading=None,bold=False):
  rows=wrap(s,width,size,'Helvetica-Bold' if bold else 'Helvetica');leading=leading or size*1.25
  for i,v in enumerate(rows):self.text(x,y+i*leading,v,size,color,bold)
  return len(rows)*leading
 def source_link(self,x,y,label,source_id,size=7):
  source=self.d['sources'][source_id];url=source.get('url') or 'https://github.com/qmu/hrns/blob/'+source['revision']+'/'+source['path']
  self.text(x,y,label,size,TEAL);tw=stringWidth(label,'Helvetica',size);self.c.linkURL(url,(x,H-y-2,x+tw,H-y+size+2),relative=0,thickness=0)
 def marker(self,x,y,p,size=3):
  c=self.c;col=p['color'];c.setStrokeColor(HexColor(col));c.setFillColor(white);c.setLineWidth(1.1);yy=H-y
  shape=p.get('marker','circle')
  if shape=='circle':c.circle(x,yy,size,fill=1,stroke=1)
  elif shape=='square':c.rect(x-size,yy-size,size*2,size*2,fill=1,stroke=1)
  elif shape in ['triangle','diamond']:
   pts=[(x,yy+size*1.25),(x-size*1.15,yy-size),(x+size*1.15,yy-size)] if shape=='triangle' else [(x,yy+size*1.3),(x-size*1.2,yy),(x,yy-size*1.3),(x+size*1.2,yy)]
   path=c.beginPath();path.moveTo(*pts[0]);[path.lineTo(*q) for q in pts[1:]];path.close();c.drawPath(path,fill=1,stroke=1)
  else:self.line(x-size,y-size,x+size,y+size,col,1.1);self.line(x-size,y+size,x+size,y-size,col,1.1)
 def radar(self,cx,cy,radius,profiles,labels=True):
  axes=self.r['axes'];angles=[math.radians(90-i*45) for i in range(8)]
  for n in range(1,6):
   pts=[(cx+radius*n/5*math.cos(a),cy-radius*n/5*math.sin(a)) for a in angles]
   for i,p in enumerate(pts):self.line(*p,*pts[(i+1)%8])
   a=math.radians(68);self.text(cx+radius*n/5*math.cos(a)+3,cy-radius*n/5*math.sin(a)+2,n,6.5,MUTED)
  for a,axis in zip(angles,axes):
   self.line(cx,cy,cx+radius*math.cos(a),cy-radius*math.sin(a),LINE,.5)
   if labels:self.text(cx+(radius+25)*math.cos(a),cy-(radius+25)*math.sin(a)+2,axis['short'],8.5,INK,True,'center')
  for p in profiles:
   pts=[None if p['ratings'][axis['id']]['value'] is None else (cx+radius*p['ratings'][axis['id']]['value']/5*math.cos(a),cy-radius*p['ratings'][axis['id']]['value']/5*math.sin(a)) for a,axis in zip(angles,axes)]
   for i,q in enumerate(pts):
    if q and pts[(i+1)%8]:self.line(*q,*pts[(i+1)%8],p['color'],2 if p['name']=='hrns' else 1.25,p.get('dash',[]))
   for q in pts:
    if q:self.marker(*q,p,2.8 if p['name']=='hrns' else 2.2)
 def header(self,page):
  self.text(32,34,'HARNESS WEEKLY REVIEW',23,INK,True)
  self.text(32,53,f"{self.d['report_id']}  |  cutoff {self.d['cutoff']}  |  published product {self.d['product_revision']}",9,MUTED)
  self.text(32,69,'Eight dimensions. Persistence excluded. No aggregate or area-based ranking.',8,MUTED)
  ps=self.d['profiles']+[dict(name='hrns prior week',color='#8A99A4',dash=[4,3],marker='circle')]
  for i,p in enumerate(ps):
   x=727+(i%3)*143;y=22+(i//3)*18;self.line(x,y,x+20,y,p['color'],1.8,p.get('dash',[]));self.marker(x+10,y,p,2.2);self.text(x+27,y+3,p['name'],8.8,p['color'],True)
  self.text(727,62,'1-5 rating | M measured-backed | D design | - unrated',8,MUTED)
  self.line(32,80,W-32,80)
 def footer(self,page):
  self.line(32,813,W-32,813);self.text(32,828,f"Snapshot {self.d['report_id']} / {self.hash[:12]}  |  {self.r['id']}  |  evidence and methods remain versioned",7,MUTED)
  self.text(W-32,828,f'{page} / 2',7,MUTED,align='right')
 def page_one(self):
  self.header(1)
  self.text(32,105,'CURRENT HARNESS PROFILES',12,INK,True)
  self.radar(244,295,149,self.d['profiles'][1:]+self.d['profiles'][:1])
  self.text(32,495,'WHAT THE EVIDENCE CURRENTLY SUPPORTS',11,INK,True)
  y=516
  for paragraph in [
   'hrns has a small measured payload and working coordination mechanisms. The common task did not pass, so these strengths are not yet proof of competitive task performance.',
   'This is the first weekly snapshot. There is no prior-week measurement: every trend is a baseline, not an improvement. Future reports compare matching tests and scoring rules.',
   'The radar is a provisional editorial profile. M marks a rating backed by measurements; D marks a design assessment. These are different kinds of evidence. Missing results are explained in each card and are never scored as zero.',
   'The next evaluation should first establish valid, comparable completion results for all five harnesses. Execution and token-efficiency coverage is the main gap. No new paid evaluation was run to prepare this review.'
  ]:
   y+=self.para(32,y,paragraph,416,10,INK,14)+13
  self.para(32,777,'Persistence is excluded. Weekly spend is not reconciled; the $1.560030 subtotal for two recent trials is not the weekly total.',416,8,MUTED,10)
  current=self.d['profiles'][0];old=self.prior['profiles'][0] if self.prior else None
  same=self.prior is not None and self.prior['rubric_id']==self.d['rubric_id']
  gx=482;gap=14;cw=(W-32-gx-gap)/2;ch=167;gy=99
  for i,axis in enumerate(self.r['axes']):
   x=gx+(i%2)*(cw+gap);y=gy+(i//2)*(ch+9);aid=axis['id'];item=self.d['dimension_reviews'][aid]
   self.rect(x,y,cw,ch)
   self.text(x+12,y+20,axis['label'].upper(),11,INK,True)
   yy=y+37
   ratings=[]
   for profile in self.d['profiles']:
    r=profile['ratings'][aid]
    val=str(r['value'])+r['basis'] if r['value'] is not None else self.d['unrated_reasons'].get(profile['name'],{}).get(aid,'Not rated')
    ratings.append(profile['name']+' '+val)
   yy+=self.para(x+12,yy,' | '.join(ratings),cw-24,8,INK,10)
   change=delta(current['ratings'][aid],old['ratings'][aid] if old else None,same)
   trend='hrns weekly change: baseline; no prior snapshot.' if old is None else 'hrns weekly rating change: '+change+'.'
   self.text(x+12,yy+2,trend,7.8,MUTED);yy+=17
   yy+=self.para(x+12,yy,item['indicator'],cw-24,9,INK,11,bold=True)+5
   yy+=self.para(x+12,yy,item['comment'],cw-24,8.5,INK,10.5)+4
   assert yy<y+ch-13,('card overflow',aid,yy,y+ch)
   self.para(x+12,y+ch-34,'Next check: '+item['next'],cw-24,7.5,MUTED,9)
   refs=item['sources'];sx=x+12
   for ref in refs:
    label=self.d['sources'][ref]['label'];self.source_link(sx,y+ch-7,label,ref,6.6);sx+=stringWidth(label,'Helvetica',6.6)+12
  self.footer(1);self.c.showPage()
 def page_two(self):
  self.header(2);self.text(32,100,'SUPPORTING RESULTS - INCLUDING FAILURES AND TESTS NOT RUN',11,INK,True)
  widths=[29,78,150,210,175,0,115]
  # Use the actual remaining width to absorb A3 fractional points.
  widths[-2]=W-64-sum(widths[:-2])-widths[-1]
  xx=[32]
  for w in widths[:-1]:xx.append(xx[-1]+w)
  y=111;self.rect(32,y,W-64,21,INK)
  for x,s in zip(xx,['ID','Dimension','Test / cohort','Observed result','Volume / API equivalent','What this result does and does not establish','Evidence / source']):self.text(x+4,y+14,s,7.6,'#FFFFFF',True)
  y+=21
  for i,e in enumerate(self.d['evidence']):
   vals=[e['id'],e['axis'],e['test'],e['result'],e['volume'],e['limit'],' '.join(self.d['sources'][ref]['label'] for ref in e['sources'])]
   lines=[wrap(s,w-8,7.5) for s,w in zip(vals,widths)];rh=max(max(len(a) for a in lines),sum(len(wrap(self.d['sources'][ref]['label'],widths[-1]-8,7.2)) for ref in e['sources']))*8.8+6
   if i%2==0:self.rect(32,y,W-64,rh)
   for j,(x,w,s) in enumerate(zip(xx,widths,vals)):
    if j==6:
     offset=0
     for ref in e['sources']:
      for label in wrap(self.d['sources'][ref]['label'],w-8,7.2):
       self.source_link(x+4,y+10+offset,label,ref,7.2);offset+=8.8
    else:self.para(x+4,y+10,s,w-8,7.5,INK,8.8,bold=j==0)
   y+=rh
  y+=13;self.text(32,y,'FAIR COMPARISON: COMMON CHECKS FOR THE NEXT REGISTERED EVALUATION',10,INK,True);y+=11
  methods=[
   ('Safety','Same allowed/prohibited actions and authority limits. Measure benign success and boundary violations; do not reward approval prompts by themselves.'),
   ('Execution','Same frozen task set, independent artifact/operational tests. Report accepted / scheduled trials, elapsed time and invalid runs separately.'),
   ('Parallelism','Same workload and total budget, serial versus fixed concurrency. Measure accepted throughput, quality, speedup, tokens and peak memory.'),
   ('Token efficiency','Reuse execution trials; count parent and child usage. Compare tokens only at matched accepted quality; retain the cost of failed trials.'),
   ('Elasticity','Same workload at fixed resource ceilings. Compare quality/time/memory curves and recovery, including parent, workers and required services.'),
   ('Extensibility','Same tool, policy hook and context extension. Check behavior, changed code and implementation/upgrade effort; mark unsupported hooks.'),
   ('Compatibility','Same small provider/tool-call/state matrix. Report passed, supported and tested contracts separately; list unavailable routes and adapters.'),
   ('Lightweightness','Clean install and identical idle/active workload. Compare installed bytes, startup time and whole-system memory; source LOC is descriptive only.')]
  for i,(label,rule) in enumerate(methods):
   lines=wrap(rule,W-210,7.8);rh=max(17,len(lines)*9.4+4)
   if i%2==0:self.rect(32,y,W-64,rh)
   self.text(38,y+10,label,8,INK,True);self.para(170,y+10,rule,W-210,7.8,INK,9.4);y+=rh
  y+=11;assert y<774,('ledger too tall',y)
  self.para(32,y,'METHOD: Keep same-model/same-budget harness trials separate from default-product trials. Freeze tasks, graders, host, permissions, versions, run order and all parent/child budgets before any paid run. Preserve every attempt. Show all 40 cells, with invalid / not run / unsupported / unavailable statuses. The current v1 radar is retained as a provisional historical profile; the method above has not yet been executed.',W-64,7.4,MUTED,9.2)
  y+=29
  self.para(32,y,'WEEKLY CHANGES: Compare only matching rubrics, tasks, models, budgets and evidence types. A changed method starts a new baseline. '+('No prior-week snapshot exists. ' if self.prior is None else 'Previous snapshot: '+self.prior['report_id']+'. ')+'Protocol: docs/reports/weekly/evaluation-method.md.',W-64,7.4,INK,9.2)
  # External design sources stay compact and clickable; local result links sit in the ledger.
  y+=29;assert y<=799,('footer overlap',y)
  exts=[(k,v) for k,v in self.d['sources'].items() if v['kind']=='web'];x=32
  for ident,source in exts:
   label=source['label'];width=stringWidth(label,'Helvetica',6.7)+16
   if x+width>W-32:x=32;y+=10
   self.source_link(x,y,label,ident,6.7);x+=width
  assert y<809,('source links overlap footer',y)
  self.footer(2);self.c.showPage()
 def save(self):self.page_one();self.page_two();self.c.save()
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--snapshot',type=Path,required=True);parser.add_argument('--previous',type=Path);parser.add_argument('--output',type=Path);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
 data=load(args.snapshot);rubric=load(args.snapshot.parent/data['rubric']);validate(data,rubric)
 previous_path=args.previous or args.snapshot.with_name(previous_week(data['report_id'])+'.json');prior=load(previous_path) if previous_path.exists() else None
 if args.previous and not previous_path.exists():raise ValueError('explicit previous snapshot missing')
 if prior:
  assert prior['report_id']==previous_week(data['report_id']),'comparison requires the immediately previous ISO week'
  prior_rubric=load(previous_path.parent/prior['rubric']);validate(prior,prior_rubric)
 report=dict(report_id=data['report_id'],prior=prior['report_id'] if prior else None,status='weekly_comparison' if prior else 'baseline',source_count=len(data['sources']),real_model_requests=0)
 if not args.check_only:
  output=args.output or args.snapshot.with_suffix('.pdf');output.parent.mkdir(parents=True,exist_ok=True);Report(output,data,rubric,prior,sha(args.snapshot)).save();report['output']=str(output)
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()

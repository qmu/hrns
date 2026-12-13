#!/usr/bin/env python3
"""Japanese A3 weekly progress: concrete changes, evidence, and unchanged limits."""
import argparse,copy,json,re
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from render_weekly_harness_report import Report,ROOT,W,H,INK,MUTED,TEAL,RED,load,sha,validate
FONT='ReportJP'
def lines(text,width,size):
 result=[];row=''
 for token in re.findall(r'[A-Za-z0-9_./+%:=-]+|\s+|.',str(text)):
  if not row and token.isspace():continue
  if row and pdfmetrics.stringWidth(row+token,FONT,size)>width:
   result.append(row.rstrip());row=''
  while pdfmetrics.stringWidth(token,FONT,size)>width:
   cut=1
   while cut<len(token) and pdfmetrics.stringWidth(token[:cut+1],FONT,size)<=width:cut+=1
   result.append(token[:cut]);token=token[cut:]
  row+=token
 if row:result.append(row.rstrip())
 return result
class JapaneseProgress(Report):
 def text(self,x,y,s,size=9,color=INK,bold=False,align='left'):
  c=self.c;c.saveState();c.setFillColor(HexColor(color));c.setFont(FONT,size)
  width=pdfmetrics.stringWidth(str(s),FONT,size)
  if align=='right':x-=width
  elif align=='center':x-=width/2
  t=c.beginText(x,H-y);t.setFont(FONT,size)
  if bold:c.setStrokeColor(HexColor(color));c.setLineWidth(.16);t.setTextRenderMode(2)
  t.textOut(str(s));c.drawText(t);c.restoreState()
 def para(self,x,y,s,width,size=8.5,color=MUTED,leading=None,bold=False):
  leading=leading or size*1.3;rows=lines(s,width,size)
  for i,row in enumerate(rows):self.text(x,y+i*leading,row,size,color,bold)
  return len(rows)*leading
 def source_link(self,x,y,label,source_id,size=7):
  source=self.d['sources'][source_id];url=source.get('url') or 'https://github.com/qmu/hrns/blob/'+source['revision']+'/'+source['path']
  self.text(x,y,label,size,TEAL);width=pdfmetrics.stringWidth(label,FONT,size)
  self.c.linkURL(url,(x,H-y-2,x+width,H-y+size+2),relative=0,thickness=0)
 def header(self,page):
  self.text(32,34,'hrns 先週レポートからの進捗',23,INK,True)
  self.text(32,55,'比較：2026年11月12日版 → 11月16日現在（前回発行から4日間）',9,MUTED)
  self.text(32,70,'実装したこと・新しく分かった実力・まだ示せていないことを分けて記載',8.5,MUTED)
  series=self.d['profiles']+[dict(name='hrns 前回（重なる）',color='#8A99A4',dash=[4,3],marker='circle')]
  for i,p in enumerate(series):
   x=727+(i%3)*143;y=22+(i//3)*18
   self.line(x,y,x+20,y,p['color'],1.8,p.get('dash',[]));self.marker(x+10,y,p,2.2);self.text(x+27,y+3,p['name'],8,p['color'])
  self.text(727,63,'レーダーは旧版の参考評価。新しい比較順位ではありません。',7.5,MUTED)
  self.line(32,81,W-32,81)
 def footer(self,page):
  self.line(32,813,W-32,813)
  self.text(32,829,'前回版を保存したまま比較 / 根拠へのリンクは各欄に掲載 / 持続性は今回の8軸から除外',7.2,MUTED)
  self.text(W-32,829,f'{page} / 2',7.5,MUTED,align='right')
 def page_one(self):
  self.header(1)
  self.text(32,105,'課題完了の証拠と管理機能は前進。速度・トークン効率の改善は未実証。',13,INK,True)
  self.text(32,135,'レーダー：再採点なし（前回と同じ参考値）',10,INK,True)
  prior=copy.deepcopy(self.prior['profiles'][0]);prior.update(name='hrns prior',color='#8A99A4',dash=[4,3])
  self.radar(244,294,128,[prior]+self.d['profiles'][1:]+self.d['profiles'][:1])
  self.para(32,459,'前回と同条件の再測定がないため、点数は据え置きです。これは開発が止まったという意味ではなく、右側に実装と検証の変化を示しています。',416,8.8,MUTED,11.3)
  self.text(32,509,'旧版の参考点数：全40セルをそのまま再掲',9.5,INK,True)
  xs=[32,132,195,258,321,384]
  self.rect(32,517,416,17)
  for x,label in zip(xs,['観点']+[p['name'] for p in self.d['profiles']]):self.text(x+4,529,label,7.2,INK)
  for i,axis in enumerate(self.r['axes']):
   y=534+i*14
   if i%2==0:self.rect(32,y,416,14)
   self.text(36,y+10,axis['label'],7.4)
   for j,p in enumerate(self.d['profiles']):
    r=p['ratings'][axis['id']];v='未評価' if r['value'] is None else str(r['value'])+(' 実' if r['basis']=='M' else ' 設')
    self.text(xs[j+1]+4,y+10,v,7.3,p['color'])
  self.para(32,660,'実＝旧版の実測に基づく参考点、設＝旧版の設計評価。新しい課題の結果を旧点数に足していません。',416,7.8,MUTED,10)
  self.text(32,694,'結局、この期間に何が変わったか',10.5,INK,True)
  y=714
  for text in self.d['progress_highlights']:
   y+=self.para(32,y,text,416,8.8,INK,11)+6
  assert y<805,('summary overflow',y)
  gx=482;gap=14;cw=(W-32-gx-gap)/2;ch=160
  for i,axis in enumerate(self.r['axes']):
   x=gx+(i%2)*(cw+gap);y=126+(i//2)*(ch+8);item=self.d['dimension_reviews'][axis['id']]
   self.rect(x,y,cw,ch);self.text(x+12,y+19,axis['label'],11,INK,True)
   for offset,key,prefix,size,leading,maxlines in [(35,'status','',7.6,9.4,2),(57,'baseline','先週：',8,10,2),(82,'indicator','現在：',8.8,11,3),(117,'comment','',7.6,9.2,2),(141,'next','次：',7.1,8.8,2)]:
    text=prefix+item[key];rows=lines(text,cw-24,size);assert len(rows)<=maxlines,('card overflow',axis['id'],key,rows)
    self.para(x+12,y+offset,text,cw-24,size,TEAL if key=='status' else INK if key in ['baseline','indicator'] else MUTED,leading,key=='indicator')
   sx=x+12
   for ref in item['sources']:
    label=self.d['sources'][ref]['label'];self.source_link(sx,y+ch-5,label,ref,6.3);sx+=pdfmetrics.stringWidth(label,FONT,6.3)+12
   assert sx<x+cw,('links overflow',axis['id'])
  self.footer(1);self.c.showPage()
 def page_two(self):
  self.header(2);self.text(32,105,'変化の根拠：前回の状態と、現在までに得た結果',12,INK,True)
  self.text(32,120,'課題・版・条件が異なる結果は「新しい証拠」とし、同条件の改善率とは扱いません。',8.4,MUTED)
  widths=[95,190,335,W-64-95-190-335-130,130];xs=[32]
  for width in widths[:-1]:xs.append(xs[-1]+width)
  y=131;self.rect(32,y,W-64,23,INK)
  for x,label in zip(xs,['観点・観測日','先週の状態','現在までに得た結果','何が言えるか／残っている条件','根拠を開く']):self.text(x+5,y+15,label,8,'#FFFFFF')
  y+=23
  for i,e in enumerate(self.d['evidence']):
   vals=[e['axis'],e['baseline'],e['result'],e['limit']]
   blocks=[lines(v,w-10,8.2) for v,w in zip(vals,widths)]
   links=sum(len(lines(self.d['sources'][ref]['label'],widths[-1]-10,7.2)) for ref in e['sources'])
   rh=max(max(map(len,blocks)),links)*10.6+8
   if i%2==0:self.rect(32,y,W-64,rh)
   for x,w,value in zip(xs,widths,vals):self.para(x+5,y+11,value,w-10,8.2,INK,10.6)
   offset=0
   for ref in e['sources']:
    for label in lines(self.d['sources'][ref]['label'],widths[-1]-10,7.2):self.source_link(xs[-1]+5,y+11+offset,label,ref,7.2);offset+=10.6
   y+=rh
  y+=17;self.text(32,y,'比較するときのルール',10.5,INK,True);y+=16
  y+=self.para(32,y,'同じ課題・モデル・ホスト・権限・親子の総予算・採点基準を揃えた場合だけ、数値の改善率を出します。課題全体の受理が先で、トークン数や時間の比較はその後です。失敗・使用量不明・未実施を残し、固定応答や試作の成功を実モデルの実力に置き換えません。',W-64,8.4,INK,11)+9
  y+=self.para(32,y,'費用：この資料のための追加ベンチマークは実施していません。グラフ比較5件の既知使用量は262,378トークン、未確定の予約は69,632トークンで、消費確定と予約は別です。週全体の請求額は未集計です。レーダーの点数・過去の不合格判定は書き換えていません。',W-64,8.2,MUTED,10.6)+10
  self.source_link(32,y,'前回のレポートを開く','BASE',7.6);self.source_link(235,y,'公平な評価方法の詳細','METHOD',7.6)
  assert y<802,('ledger overflow',y)
  self.footer(2);self.c.showPage()
def main():
 p=argparse.ArgumentParser();p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--previous',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--font',default='/Library/Fonts/Arial Unicode.ttf');a=p.parse_args()
 pdfmetrics.registerFont(TTFont(FONT,a.font))
 d=load(a.snapshot);prior=load(a.previous);rubric=copy.deepcopy(load(a.snapshot.parent/d['rubric']))
 validate(d,rubric);assert d['profiles']==prior['profiles']
 names={'safety':'安全性','execution':'実行力','parallelism':'並列性','tokens':'トークン効率','elasticity':'伸縮性','extensibility':'拡張性','compatibility':'互換性','lightweight':'軽量性'}
 for axis in rubric['axes']:axis['label']=names[axis['id']];axis['short']=names[axis['id']]
 a.output.parent.mkdir(parents=True,exist_ok=True);report=JapaneseProgress(a.output,d,rubric,prior,sha(a.snapshot));report.c.setTitle('hrns 先週レポートからの進捗 2026-11-16');report.save()
 print(json.dumps({'output':str(a.output),'pages':2,'language':'ja','new_model_requests':0},ensure_ascii=False))
if __name__=='__main__':main()

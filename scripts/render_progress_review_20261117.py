#!/usr/bin/env python3
"""Dated Japanese A3 progress review; documentation only, no inference."""
import argparse,copy,hashlib,json,sqlite3
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from render_weekly_progress_report_ja import JapaneseProgress,lines,FONT
from render_weekly_harness_report import ROOT,W,H,INK,MUTED,TEAL,RED,load,sha

class Review(JapaneseProgress):
 def header(self,page):
  self.text(32,33,'hrns 開発進捗レビュー',23,INK,True)
  self.text(32,54,'前回11/16版 → 11/17の記録まで / 実装・課題達成・消費量・未解決点を分けて比較',9,MUTED)
  self.text(32,70,'結論：比較と診断は前進。省トークン候補の既定導入と、9軸の上位実証は未達。',9,TEAL,True)
  for i,p in enumerate(self.d['profiles']+[dict(name='hrns 前回（同点）',color='#8A99A4',dash=[4,3],marker='circle')]):
   x=724+(i%3)*145;y=22+(i//3)*18
   self.line(x,y,x+18,y,p['color'],1.8,p.get('dash',[]));self.marker(x+9,y,p,2.1);self.text(x+24,y+3,p['name'],7.7,p['color'])
  self.text(724,65,'線は11/12の旧参考評価。現在の競合順位ではない。',7.4,MUTED)
  self.line(32,82,W-32,82)
 def footer(self,page):
  self.line(32,813,W-32,813)
  self.text(32,829,'証拠カットオフ '+self.d['evidence_revision'][:9]+' / 前回版は保存 / 本レポート作成の追加モデル要求 0',7.3,MUTED)
  self.text(W-32,829,f'{page} / 2',7.5,MUTED,align='right')
 def limited(self,x,y,text,width,size,leading,maxlines,color=INK,bold=False):
  parts=str(text).split('\n');rows=[lines(part,width,size) for part in parts]
  assert sum(map(len,rows))<=maxlines,('overflow',text,rows)
  total=0
  for part in parts:total+=self.para(x,y+total,part,width,size,color,leading,bold)
  return total
 def table(self,x,y,widths,headers,rows,size=8.8,rowmin=25):
  xs=[x]
  for w in widths[:-1]:xs.append(xs[-1]+w)
  total=sum(widths);self.rect(x,y,total,24,INK)
  for xx,w,text in zip(xs,widths,headers):self.limited(xx+6,y+16,text,w-12,8.5,10,1,'#FFFFFF',True)
  y+=24
  for i,row in enumerate(rows):
   blocks=[str(v).split('\n') for v in row]
   height=max(rowmin,max(sum(len(lines(s,w-12,size)) for s in parts) for parts,w in zip(blocks,widths))*(size+2)+9)
   if i%2==0:self.rect(x,y,total,height)
   for xx,w,parts in zip(xs,widths,blocks):
    yy=y+13
    for s in parts:yy+=self.para(xx+6,yy,s,w-12,size,INK,size+2)
   y+=height
  return y
 def page_one(self):
  self.header(1)
  self.text(32,106,'全体像：比較を増やし、効果がない案も判定できた',12,INK,True)
  self.text(32,130,'8軸レーダー：旧参考値を保持、再採点なし',10,INK,True)
  prior=copy.deepcopy(self.d['profiles'][0]);prior.update(name='hrns previous',color='#8A99A4',dash=[4,3])
  self.radar(244,295,126,[prior]+self.d['profiles'][1:]+self.d['profiles'][:1])
  self.limited(32,459,'点数は11/12版から据え置き。旧参考の実測・設計評価を混在させた図であり、現在の実力や面積による順位を示しません。未評価は線の欠落で表します。',416,8.5,11,4,MUTED)
  self.text(32,509,'旧参考値の内訳（実＝実測根拠 / 設＝設計判断）',9.3,INK,True)
  axes=self.r['axes'];names=[p['name'] for p in self.d['profiles']]
  rows=[]
  for a in axes:
   rows.append([a['short']]+[('未評価' if p['ratings'][a['id']]['value'] is None else str(p['ratings'][a['id']]['value'])+('実' if p['ratings'][a['id']]['basis']=='M' else '設')) for p in self.d['profiles']])
  self.table(32,520,[93,58,58,71,58,78],['観点']+names,rows,7.6,17)
  self.text(32,714,'今回の判断',10.5,INK,True)
  self.limited(32,735,'説明短縮：既定導入を見送り。\n必要時のツール取得：候補未実行で比較停止。\n4者比較：TTLは全者合格、他課題の取りこぼしも明確化。',416,9.1,12,5,INK)
  gx=482;gap=14;cw=(W-32-gx-gap)/2;ch=160
  for i,item in enumerate(self.d['reviews']):
   x=gx+(i%2)*(cw+gap);y=104+(i//2)*170
   self.rect(x,y,cw,ch);self.text(x+12,y+19,item['axis'],12,INK,True)
   self.limited(x+12,y+36,item['status'],cw-24,8.2,10,1,TEAL,True)
   self.limited(x+12,y+54,'前回：'+item['baseline'],cw-24,8.3,10,2,MUTED)
   self.limited(x+12,y+83,'現在：'+item['current'],cw-24,9.1,11,3,INK,True)
   self.limited(x+12,y+119,item['comment'],cw-24,8,9.6,2,MUTED)
   self.limited(x+12,y+141,item['next'],cw-24,7.7,9,1,MUTED)
   self.source_link(x+12,y+155,self.d['sources'][item['source']]['label'],item['source'],6.9)
  self.limited(32,789,'持続性は依頼どおりレーダーから除外。開発目標には残す：数日・数週間にわたり有用な目標を自律継続できる実証は未完了。cronの反復や稼働時間で代替しない。',W-64,8.4,11,2,INK)
  self.footer(1);self.c.showPage()
 def page_two(self):
  self.header(2);self.text(32,105,'根拠サマリー：同じモデルでの4者比較と、候補A/Bの結果',12,INK,True)
  self.text(32,122,'明示手順の4者比較：gpt-6-luna / low、同じ課題・独立採点・保護ファイル・資源上限。Codexは共通MCP設定。',8.7,MUTED)
  y=self.table(32,135,[174,238,238,238,W-64-174-238*3],['課題','hrns','Pi','OpenCode','Codex（共通MCP）'],[
   ['TTL','合格 / 44,100','合格 / 20,588','合格 / 47,655','合格 / 210,636'],
   ['フレーム修復','不合格104/105 / 62,044','不合格104/105 / 20,007','不合格104/105 / 97,054','合格105/105 / 92,737'],
   ['ジャーナル','未実行','合格130/130 / 27,866','不合格129/130 / 79,720','未確定（機能130/130）\n既知73,448＋予約1,178,000'],
   ['グラフ / CSV','未実行','未実行','未実行','未実行']],8.7,28)
  self.limited(32,y+16,'各セル＝状態 / 既知トークン。全体11/20でHTTP503により停止。機能だけの合格を正常完了へ置き換えず、未実行を不合格や0点にしない。',W-64,8.5,11,1,INK)
  self.limited(32,y+31,'4者すべてが合格したTTLだけでは、hrnsはPiの2.14倍、OpenCodeより約7.5%少ない。1課題から総合順位は出せない。Claude Codeは別モデルの製品比較枠。',W-64,8.5,11,1,MUTED)
  y=333;left=542;rightx=602;rightw=W-32-rightx
  self.text(32,y,'説明短縮A/B：完了した最初の5課題',10.6,INK,True)
  self.table(32,y+13,[90,164,164,124],['課題','通常Full','説明短縮Full','判定'],[
   ['フレーム','合格 / 49,066','不合格 / 83,499','品質低下'],
   ['ジャーナル','合格 / 61,142','合格 / 117,519','消費増'],
   ['グラフ','合格 / 43,072','合格 / 76,386','消費増'],
   ['CSV','合格 / 52,834','合格 / 43,644','17.4%減'],
   ['TTL','合格 / 83,829','不合格 / 87,341','品質低下'],
   ['合計','5/5 / 289,943','3/5 / 408,389','既定化見送り']],8.5,24)
  self.limited(32,548,'全20試行は12試行で中継切断により停止。CSVだけを選んで改善とはしない。双方合格の3組でも、候補/通常のトークン比の中央値は1.773。',left,8.4,10.8,3,INK)
  self.limited(32,586,'別候補「必要時取得」は最初の通常Fullが未確定となり1/20で停止。候補は未実行。初回要求35,219→20,752バイト、互換性12テスト成功は準備の証拠であり、実トークン節約ではない。',left,8.4,10.8,4,MUTED)
  self.text(rightx,y,'実験費用：今回照合した8登録（目標全体の総額ではない）',10.1,INK,True)
  rows=[[e['label'],f"{e['requests']:,}",f"{e['known_tokens']:,}",f"{e['reserved_tokens']:,}"] for e in self.d['spend']]
  t=self.d['totals'];rows.append(['合計',f"{t['requests']:,}",f"{t['known_tokens']:,}",f"{t['reserved_tokens']:,}"])
  self.table(rightx,y+13,[185,48,119,rightw-352],['登録','要求','既知token','未決済の予約'],rows,8.1,21)
  self.limited(rightx,581,'未決済3要求。予約3,534,000は実消費ではなく保守的な未確定枠。既知使用量に足して「消費確定」としない。',rightw,8.2,10.5,3,INK)
  self.limited(rightx,618,'過去の固定単価換算：既知 約$7.92、未決済予約上限 約$5.83。請求額・現在価格ではない。旧アカウントの不明分、開発AI、機械費などは集計外。',rightw,8.1,10.4,3,MUTED)
  self.line(32,662,W-32,662)
  cards=[('製品・評価で増えたもの','読込8範囲と圧縮記録の追随を修正。機能合格・保護入力・最終ソース検証を分離し、全4ハーネスへ共通の明示手順を適用。'),('中継で分かったこと','TCP分割に依存するヘッダー判定を修正。固定応答でも31要求後に切断を再現。削除前は中継が稼働中・OOMなし。元の原因は未解決。'),('次の優先順位','有料比較を増やさず、間欠切断を固定データで切り分ける。その後、機能を保つ必要時取得と要件の網羅を別々に評価。9軸の一般的上位はすべて未証明。')]
  cw=(W-64-28)/3
  for i,(title,body) in enumerate(cards):
   x=32+i*(cw+14);self.text(x,682,title,10,INK,True);self.limited(x,701,body,cw,8.5,11,5,INK)
  self.text(32,766,'根拠を開く（クリック可能）',8.4,INK,True)
  refs=['PREV','FOUR','AB','STABLE','INPUT','SOURCE','METHOD','HIST','FAN','BOUND','LOAD','SIZE']
  for i,ref in enumerate(refs):self.source_link(32+(i%6)*188,783+(i//6)*16,self.d['sources'][ref]['label'],ref,7.3)
  self.footer(2);self.c.showPage()

def main():
 p=argparse.ArgumentParser();p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
 d=load(args.snapshot);prior=load(ROOT/'docs/reports/weekly/2026-W47-ja.json')
 held=lambda profiles:[(p['name'],{a:{k:r[k] for k in ('value','basis','comparison_key')} for a,r in p['ratings'].items()}) for p in profiles]
 assert held(d['profiles'])==held(prior['profiles'])
 for source in d['sources'].values():assert sha(ROOT/source['path'])==source['sha256']
 for item in d['spend']:
  assert sha(ROOT/item['path'])==item['sha256']
  db=sqlite3.connect(f"file:{ROOT/item['path']}?mode=ro",uri=True);assert db.execute('pragma integrity_check').fetchone()[0]=='ok';db.close()
 r=copy.deepcopy(load(ROOT/'docs/reports/weekly/rubric-v1.json'));names={'safety':'安全性','execution':'実行力','parallelism':'並列性','tokens':'効率性','elasticity':'伸縮性','extensibility':'拡張性','compatibility':'互換性','lightweight':'軽量性'}
 for a in r['axes']:a['label']=names[a['id']];a['short']=names[a['id']]
 pdfmetrics.registerFont(TTFont(FONT,'/Library/Fonts/Arial Unicode.ttf'))
 args.output.parent.mkdir(parents=True,exist_ok=True);report=Review(args.output,d,r,prior,sha(args.snapshot));report.c.setTitle('hrns 開発進捗レビュー 2026-11-17 / 前回11-16版との比較');report.save()
 print(json.dumps(dict(output=str(args.output),pages=2,language='ja',new_model_requests=0),ensure_ascii=False))
if __name__=='__main__':main()

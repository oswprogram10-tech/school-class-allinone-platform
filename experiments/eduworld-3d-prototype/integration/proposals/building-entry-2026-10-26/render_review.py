"""Render the review document; does not change game runtime or asset data."""
from pathlib import Path
import html
import re
from markdown_it import MarkdownIt

root=Path(__file__).resolve().parent
source=(root/'plan.md').read_text(encoding='utf-8')
content=MarkdownIt('commonmark',{'html':False}).enable('table').render(source)
navigation=[]
def heading(match):
    label=match.group(1); key=f'section-{len(navigation)+1}'
    navigation.append((key,re.sub('<[^>]*>','',label)))
    return f'<h2 id="{key}">{label}</h2>'
content=re.sub(r'<h2>(.*?)</h2>',heading,content)
content=content.replace('<table>','<div class="table-scroll"><table>').replace('</table>','</table></div>')
nav=''.join(f'<a href="#{key}">{html.escape(label)}</a>' for key,label in navigation)
css='''
:root{color-scheme:light dark;--bg:light-dark(#f3f1e9,#192322);--paper:light-dark(#fffdf6,#23312e);--ink:light-dark(#304b48,#e1eae2);--muted:light-dark(#607773,#abc0b7);--line:light-dark(#d7dfd6,#465951);--accent:light-dark(#346e66,#9ccfc1)}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.8 'Malgun Gothic',system-ui,sans-serif}a{color:var(--accent);text-underline-offset:3px}header{max-width:1180px;margin:auto;padding:32px 28px 12px}header p{color:var(--muted);margin:0}header strong{font-weight:600;color:var(--ink)}.layout{max-width:1180px;margin:auto;display:grid;grid-template-columns:200px minmax(0,1fr);gap:32px;padding:12px 28px 60px}nav{align-self:start;position:sticky;top:18px;display:grid;gap:10px;font-size:13px}nav a{text-decoration:none}main{min-width:0;background:var(--paper);padding:30px 34px}h1{font-size:29px;line-height:1.45;margin:0 0 18px}h2{font-size:23px;padding-top:24px;border-top:1px solid var(--line);margin-top:40px;scroll-margin-top:20px}h3{font-size:18px;margin-top:28px}p{margin:14px 0}li{margin:8px 0}strong{font-weight:600}.table-scroll{overflow-x:auto;margin:24px 0}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.65}th,td{padding:12px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line);min-width:115px}th{background:var(--bg);font-weight:600}td:first-child{min-width:130px}code{font-size:.9em;word-break:break-word;white-space:normal;background:var(--bg);padding:2px 4px}pre{overflow:auto;background:var(--bg);padding:16px}pre code{padding:0;white-space:pre}footer{max-width:1180px;margin:auto;padding:0 28px 40px;color:var(--muted);font-size:13px}@media(max-width:850px){.layout{display:block;padding:12px 16px 30px}nav{position:static;display:flex;flex-wrap:wrap;gap:8px 16px;margin-bottom:22px}main{padding:22px 18px}header{padding:24px 20px 8px}h1{font-size:25px}}@media print{body{background:white;color:black}header,nav,footer{display:none}.layout{display:block;padding:0}main{padding:0;background:white}a{color:inherit}h2{break-after:avoid}.table-scroll{overflow:visible}table{font-size:11px}tr{break-inside:avoid}}
'''
page=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>건물 출입 기능 · 구현 전 검토안</title><style>{css}</style></head><body><header><p><strong>EDUWORLD · 사용자 검토용</strong> · 2026-10-26 · 기능 구현 전</p><p>추천 설정 → 현재 상태 → 방식 비교 → 구현 범위 → 제작 규칙 순으로 검토하세요.</p></header><div class="layout"><nav aria-label="문서 목차">{nav}<a href="plan.md">원문</a><a href="research-sources.json">조사 기록</a></nav><main>{content}</main></div><footer>이 문서는 구현 제안입니다. 기존 게임 소스·운영 데이터·배포 상태를 변경하지 않았습니다.</footer></body></html>'''
(root/'review.html').write_text(page,encoding='utf-8')
print('Review document rendered:',len(page.encode('utf-8')),'bytes')

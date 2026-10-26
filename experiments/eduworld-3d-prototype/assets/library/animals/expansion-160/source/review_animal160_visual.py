"""Readable eight-model contact sheets, generated from exported PNGs."""
import json
from pathlib import Path
from PIL import Image,ImageDraw
from asset_paths import collection
from world_common import font
OUT=collection('animals')/'expansion-160'
for g in range(20):
    records=[]
    for n in range(g*8+1,g*8+9):
        paths=list(OUT.glob(f'{n:03d}-*/*.asset.json'))
        if paths:records.append(json.loads(paths[0].read_text(encoding='utf-8')))
    if len(records)!=8:continue
    sheet=Image.new('RGB',(1600,860),'#f2efe7');d=ImageDraw.Draw(sheet)
    d.text((20,10),f"{g+1:02d} · {records[0]['group']} · 자동 화면 맞춤",font=font(25),fill='#344b63')
    for j,r in enumerate(records):
        x=j%4*400;y=45+j//4*405
        with Image.open(OUT/r['preview']) as im:im.thumbnail((390,340));sheet.paste(im,(x+(400-im.width)//2,y))
        d.text((x+10,y+336),f"{r['number']:03d} {r['koreanName']}",font=font(20),fill='#344b63')
        dim=r['dimensionsGameUnits'];d.text((x+10,y+364),f"W{dim['width']:.3f} D{dim['depth']:.3f} H{dim['height']:.3f}",font=font(17),fill='#61757a')
    sheet.save(OUT/f'group-{g+1:02d}.jpg',quality=94)
print('Readable group sheets refreshed.')

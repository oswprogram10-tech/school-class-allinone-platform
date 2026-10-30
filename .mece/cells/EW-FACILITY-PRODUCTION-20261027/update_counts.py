from pathlib import Path
root=Path(__file__).resolve().parents[3]/'experiments/eduworld-3d-prototype/assets/library/buildings/facility-expansion-20261027/source'
p=root/'publish_facilities.py';s=p.read_text(encoding='utf-8')
for a,b in [('399','430'),('계획520','계획551'),('신규보충90','신규보충121'),('원안520행','원안551행'),('520행 대응표','551행 대응표'),('건물210·옥외/부속설비110·실내모듈79개','건물250·옥외/부속설비100·실내모듈80개')]:s=s.replace(a,b)
s=s.replace("p.add_argument('--gallery-only',action='store_true');","p.add_argument('--gallery-only',action='store_true');p.add_argument('--only-new',action='store_true');")
s=s.replace('pool.map(views,rows)','pool.map(views,[r for r in rows if not args.only_new or not (OUT/r["preview"]).exists()])');p.write_text(s,encoding='utf-8')
p=root/'validate_facilities.cjs';s=p.read_text(encoding='utf-8')
for a,b in [('399','430'),('plan.types.length,520','plan.types.length,551'),('mapping.length,520','mapping.length,551'),(')).size,520',')).size,551'),('lessons.length,240','lessons.length,250'),('/240','/250'),('buildings:240','buildings:250'),('interiorModules:79','interiorModules:80'),('outdoorEquipment:80','outdoorEquipment:100'),('placementCases:3192','placementCases:3440'),('authoritativeEntryExit:240','authoritativeEntryExit:250')]:s=s.replace(a,b)
p.write_text(s,encoding='utf-8')

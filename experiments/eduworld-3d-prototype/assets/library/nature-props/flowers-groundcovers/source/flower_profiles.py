"""Explicit botanical design profiles for every listed genus; game proportions."""
import hashlib

PROFILES={}
def add(names,form='star',h=.45,size=.075,color='DEADC6',leaf='oval',petals=5,count=3,**kw):
    for name in names.split():
        PROFILES[name]=dict(form=form,h=h,size=size,color=color,leaf=leaf,petals=petals,count=count,**kw)

add('Zinnia', 'double',.65,.115,'E9A6BD',count=3,petals=12)
add('Cosmos','daisy',.9,.115,'E7B3C8',leaf='thread',petals=8)
add('Tagetes','double',.5,.10,'E6B85C',leaf='pinnate',petals=10)
add('Helianthus','daisy',1.45,.21,'EBCB6D',leaf='heart',petals=16,count=2,center='94735C')
add('Petunia Calibrachoa','funnel',.3,.095,'C5B1DF',count=6)
add('Viola','pansy',.20,.065,'BBA6DC',leaf='heart',count=5)
add('Antirrhinum','snap-spike',.65,.055,'E8B1BE',count=3)
add('Impatiens','flat',.4,.075,'ECAEBE',count=5)
add('Begonia','begonia',.3,.062,'E9A7B8',leaf='asymmetric',petals=4,count=5)
add('Celosia','plume',.55,.11,'E1A4B1',leaf='lance',count=3)
add('Gomphrena','pom',.45,.065,'C19BC3',count=5)
add('Salvia','tube-spike',.55,.043,'B7ACD7',count=4)
add('Verbena','corymb',.35,.04,'C6A9D8',count=4)
add('Lobularia','corymb',.13,.026,'F1EADB',leaf='lance',count=6,petals=4)
add('Lobelia','lobelia',.28,.04,'A1B8DB',leaf='lance',count=6)
add('Calendula','double',.42,.10,'E8B662',petals=14)
add('Centaurea','thistle',.6,.075,'9CB7DD',leaf='lance',count=4)
add('Papaver Eschscholzia','poppy',.55,.12,'EBAA8A',leaf='thread',petals=4)
add('Nigella','nigella',.45,.09,'AFBFE0',leaf='thread',count=4)
add('Consolida Delphinium','delphinium-spike',1.0,.06,'AEB9DC',leaf='palmate',count=3)
add('Lathyrus','pea',.8,.07,'D8AEC8',leaf='pinnate',count=5)
add('Tropaeolum','funnel',.3,.095,'E9B365',leaf='peltate',count=5)
add('Portulaca','poppy',.12,.065,'EBB3C7',leaf='succulent',count=6)
add('Mirabilis','funnel',.55,.08,'E5A5C7',count=4)
add('Cleome','spider',.95,.075,'DEB8CE',leaf='palmate',petals=4)
add('Ageratum','pom',.27,.055,'ACB5DA',count=7)
add('Nicotiana','funnel',.8,.055,'EBEBD9',leaf='large-oval',count=4)
add('Phlox','corymb',.6,.045,'DAB5D8',leaf='lance',count=4)
add('Clarkia','poppy',.45,.09,'E6ACC2',petals=4,count=4)
add('Gypsophila','airy',.55,.025,'F2EBDD',leaf='lance',count=3)
add('Osteospermum Gazania Glebionis','daisy',.35,.09,'EBCE82',leaf='lance',petals=14,count=4)
add('Scabiosa','pincushion',.55,.08,'BCADD2',count=4)
add('Lavatera','hibiscus',.75,.12,'DAB3CE',leaf='lobed')
add('Amaranthus','tail',.85,.07,'C29C9C',leaf='large-oval')
add('Eustoma','rose',.6,.10,'D9B7D8',count=3)
add('Torenia Nemesia Diascia','snap',.3,.05,'C2B2DC',count=6)
add('Paeonia','double',.68,.16,'ECC3CF',leaf='pinnate',petals=10)
add('Dahlia','double',.8,.13,'DAACC2',petals=12)
add('Chrysanthemum Dendranthema','double',.5,.085,'E7D39A',leaf='lobed',petals=12,count=4)
add('Echinacea','cone',.8,.13,'D2ABC6',leaf='lance',petals=13)
add('Rudbeckia','cone',.7,.115,'E5CA72',leaf='lance',petals=12,center='8D735C')
add('Coreopsis','daisy',.55,.08,'EBD271',leaf='lance',petals=8,count=5)
add('Gaillardia','bicolor-daisy',.55,.10,'E0AA86',leaf='lance',petals=13)
add('Leucanthemum','daisy',.65,.11,'F3EDE2',petals=15,count=3)
add('Helenium','cone',.75,.09,'DCC27B',petals=11,count=4)
add('Symphyotrichum Aster','daisy',.65,.07,'C8B9D9',petals=14,count=5)
add('Dianthus','fringed',.3,.065,'DDB0CA',leaf='lance',petals=5,count=5)
add('Achillea','umbel',.6,.025,'EBDBBB',leaf='thread',count=4)
add('Lavandula','lavender',.47,.035,'B6ABD1',leaf='needle',count=7,foliage='A9BAA9')
add('Nepeta','tube-spike',.4,.033,'B5B4D8',count=5)
add('Monarda','monarda',.7,.10,'D9A5B9')
add('Penstemon','bell-spike',.65,.045,'DAC8DA',leaf='lance')
add('Lupinus','pea-spike',.8,.045,'A9B8D9',leaf='palmate')
add('Alcea','cup-spike',1.45,.11,'E7B9CA',leaf='lobed',count=2)
add('Digitalis','bell-spike',1.15,.07,'D6B4CD',count=2)
add('Aquilegia','columbine',.5,.075,'C2B0DA',leaf='trifoliate',count=4)
add('Lamprocapnos','heart-raceme',.5,.065,'E6B0BF',leaf='pinnate',count=2)
add('Astilbe','plume',.65,.075,'E1BCCE',leaf='pinnate',count=4)
add('Hosta','hosta',.48,.048,'C6BADA',leaf='large-oval',count=3)
add('Heuchera','airy',.5,.023,'DFA5B5',leaf='lobed',count=4)
add('Helleborus','cup',.3,.09,'DED1BD',leaf='palmate',petals=5,count=4)
add('Primula','primrose',.27,.065,'E3B4C8',leaf='oval',count=4)
add('Geranium','star',.3,.06,'CBB0D2',leaf='palmate',count=5)
add('Campanula','bell',.5,.07,'B9B6DC',leaf='lance',count=4)
add('Veronica','spike',.5,.028,'A4B5D9',leaf='lance',count=5)
add('Liatris','spike',.7,.045,'C3A8D2',leaf='blade',count=4)
add('Platycodon','balloon',.55,.09,'B0B9E0',leaf='lance',count=4)
add('Hibiscus','hibiscus',.95,.18,'E1B8C7',leaf='lobed',count=3)
add('Anemone','star',.38,.085,'EAE5E0',leaf='lobed',petals=7,count=4)
add('Tradescantia','flat',.4,.06,'AAB4DC',leaf='blade',petals=3,count=4)
add('Baptisia','pea-spike',.75,.05,'A8B8D6',leaf='trifoliate',count=4)
add('Asclepias','milkweed',.6,.03,'E5B37B',leaf='lance',count=4)
add('Eupatorium','umbel',1.05,.03,'D5B8CC',leaf='whorled',count=3)
add('Ligularia','daisy',.8,.07,'E5CA73',leaf='round',count=4)
add('Tricyrtis','toad-lily',.55,.065,'D3C2DB',count=4)
add('Trollius','cup',.5,.08,'E7C87B',leaf='lobed',petals=9)
add('Bergenia','corymb',.35,.04,'DEAFC3',leaf='large-oval',count=3)
add('Brunnera','airy',.35,.025,'A6C9DF',leaf='heart',count=4,foliage='B3C7AC')
add('Pulmonaria','corymb',.28,.035,'B9B5D9',leaf='large-oval',count=4,foliage='A4BC9C',spotted=True)
add('Geum','flat',.4,.07,'E7B68F',leaf='pinnate',count=4)
add('Astrantia','astrantia',.48,.06,'DCBDCB',leaf='palmate',petals=11,count=4)
add('Alchemilla','airy',.32,.02,'D8DD9E',leaf='round',count=5)
add('Filipendula','plume',.8,.07,'E0D5C5',leaf='pinnate')
add('Eryngium','eryngium',.55,.075,'ABC2D4',leaf='lobed')
add('Kniphofia','torch',.75,.07,'DDB18A',leaf='blade',count=3)
add('Stokesia','thistle',.45,.095,'BCC2DE',count=3)
add('Doronicum','daisy',.4,.085,'EAD477',petals=15,count=4)
add('Oenothera','poppy',.65,.11,'E7D27F',leaf='lance',petals=4,count=4)
add('Tulipa','tulip',.4,.105,'E4B6C6',leaf='blade',petals=6,count=3)
add('Narcissus','daffodil',.38,.085,'EFDEA3',leaf='blade',petals=6,count=3)
add('Hyacinthus','hyacinth',.3,.045,'B9B4D8',leaf='blade',count=2)
add('Crocus','crocus',.15,.065,'BEB6DB',leaf='needle',petals=6,count=5)
add('Muscari','grape',.2,.02,'A4B0D1',leaf='blade',count=4)
add('Allium','globe',.75,.025,'BFB1D3',leaf='blade',count=3)
add('Galanthus','snowdrop',.16,.045,'F3EEDF',leaf='blade',petals=3,count=4)
add('Scilla Chionodoxa','star',.16,.05,'A8C1DF',leaf='blade',petals=6,count=5)
add('Fritillaria','crown',.9,.08,'DBAC7D',leaf='whorled',petals=6,count=2)
add('Iris','iris',.48,.115,'B2B6DA',leaf='sword',petals=6,count=3)
add('Ranunculus','double',.3,.08,'E9C6B3',leaf='lobed',petals=10,count=4)
add('Lilium','lily',.85,.13,'E6C29A',leaf='whorled',petals=6,count=2)
add('Gladiolus','iris-spike',.95,.075,'DBB5C8',leaf='sword',count=2)
add('Freesia','freesia',.4,.065,'EADBAB',leaf='blade',count=3)
add('Crocosmia','freesia',.65,.055,'E3AE83',leaf='sword',count=3)
add('Canna','canna',1.05,.12,'D9AE92',leaf='large-oval',count=2)
add('Zephyranthes','lily',.2,.07,'F3ECDD',leaf='blade',count=5)
add('Amaryllis Hippeastrum','lily',.55,.12,'DDA7B8',leaf='blade',count=3)
add('Nerine','spider',.45,.09,'E0B7D0',leaf='blade',petals=6,count=4)
add('Colchicum','crocus',.15,.075,'CDB5D6',leaf='none',petals=6,count=4)
add('Cyclamen','cyclamen',.18,.06,'DCB2CA',leaf='heart',count=5,spotted=True)
add('Leucojum','snowflake',.35,.05,'F0EBDF',leaf='blade',petals=6,count=4)
add('Ixia Sparaxis','star',.35,.065,'E5BEA5',leaf='sword',petals=6,count=4)
add('Tigridia','tigridia',.45,.11,'E6C995',leaf='sword',petals=3,count=3)
add('Ornithogalum','star',.28,.055,'F0EBDC',leaf='blade',petals=6,count=4)
add('Erythronium','reflex-lily',.23,.085,'D6AFCD',leaf='large-oval',petals=6,count=3,spotted=True)
add('Camassia','star-spike',.6,.05,'B2B8DE',leaf='blade',petals=6,count=3)
add('Hyacinthoides','bell-spike',.33,.045,'A8B2D4',leaf='blade',count=3)
add('Corydalis','spur-spike',.32,.04,'C3AFD5',leaf='pinnate',count=4)
add('Eranthis','cup',.13,.065,'E8D17B',leaf='lobed',petals=7,count=4)
add('Arum Zantedeschia','spathe',.55,.13,'F0EADB',leaf='arrow',count=3)
add('Jeffersonia','flat',.2,.055,'C4B6D9',leaf='bilobed',petals=8,count=4)
add('Adonis','cup',.17,.065,'E8D075',leaf='thread',petals=12,count=3)
add('Hepatica','flat',.12,.05,'CAB9DF',leaf='trilobed',petals=7,count=4)
add('Pulsatilla','nod-cup',.2,.07,'B8A7BE',leaf='thread',petals=6,count=3,foliage='B6C4A7')
add('Convallaria','lily-of-valley',.22,.025,'F2ECE2',leaf='large-oval',count=3)
add('Polygonatum','solomon',.45,.026,'E6E6C9',leaf='oval',count=3)
add('Patrinia','umbel',.7,.025,'E5D17D',leaf='pinnate',count=4)
add('Gentiana','gentian',.27,.065,'A8B3D4',leaf='lance',count=4)
add('Hemerocallis','lily',.65,.12,'E6C17D',leaf='blade',petals=6,count=3)
add('Phedimus','sedum-flower',.25,.028,'EBD27C',leaf='succulent',count=6)
add('Saxifraga','saxifrage',.2,.04,'F0E8DF',leaf='round',petals=5,count=5,spotted=True)
add('Caltha','cup',.28,.075,'E7D278',leaf='heart',petals=5,count=4)
add('Sanguisorba','catkin',.6,.045,'B79BA6',leaf='pinnate',count=4)
add('Thalictrum','airy',.85,.035,'CBB6D7',leaf='trifoliate',count=3)
add('Aconitum','hood-spike',.7,.05,'ACB4D2',leaf='palmate',count=3)
add('Leontopodium','edelweiss',.16,.065,'EAE9D9',leaf='lance',petals=7,count=4,foliage='B8C5B1')
add('Lychnis','fringed',.55,.07,'E2B0B8',leaf='lance',petals=5,count=4)

# Flower shrubs: leaf-bearing structural branches with blooms at actual tips.
add('Rosa','rose',1.0,.10,'E2B5C5',leaf='pinnate',petals=8,count=9,habit='shrub')
add('Hydrangea','hydrangea',1.1,.038,'C1BEDD',leaf='large-oval',petals=4,count=6,habit='shrub')
add('Rhododendron','funnel',1.05,.075,'E2B5D0',count=8,habit='shrub')
add('Syringa','panicle',1.3,.023,'C7B8D5',count=5,habit='shrub')
add('Forsythia','star',1.15,.045,'EAD682',leaf='none',petals=4,count=9,habit='shrub')
add('Spiraea','corymb',.9,.022,'EDE8DD',count=8,habit='shrub')
add('Weigela','funnel',1.,.052,'DEAFC3',count=8,habit='shrub')
add('Deutzia Philadelphus','flat',1.1,.055,'F0EADF',petals=5,count=8,habit='shrub')
add('Viburnum','hydrangea',1.2,.033,'F1EBDD',petals=5,count=6,habit='shrub')
add('Buddleja','panicle',1.2,.023,'BCACCF',leaf='lance',count=5,habit='shrub')
add('Kerria','flat',1.05,.07,'E7D27D',petals=5,count=8,habit='shrub')
add('Camellia Gardenia','rose',1.1,.10,'F0E6DA',petals=9,count=6,habit='shrub',foliage='82A784')
add('Daphne','corymb',.7,.035,'E4BDCE',leaf='lance',petals=4,count=7,habit='shrub')
add('Abelia','funnel',.8,.045,'E8CFD5',count=9,habit='shrub')
add('Chaenomeles','flat',.85,.07,'DDA7AD',petals=5,count=9,habit='shrub')

# Low, spreading groundcover specializations.
add('Iberis','candytuft',.18,.025,'F2EDDF',petals=4,count=7,habit='mat')
add('Armeria','pom',.22,.047,'E1B7CB',leaf='blade',count=7,habit='mat')
add('Thymus','thyme',.09,.017,'D0B5D1',leaf='tiny',count=8,habit='mat')
add('Saponaria','star',.13,.037,'DEB8D0',count=7,habit='mat')
add('Sedum','sedum-flower',.10,.022,'E7D479',leaf='succulent',petals=5,count=8,habit='succulent')
add('Delosperma','iceplant',.1,.06,'D4ABD0',leaf='succulent',petals=14,count=7,habit='succulent')
add('Aurinia Alyssum','corymb',.16,.024,'EBD477',leaf='lance',petals=4,count=7,habit='mat')
add('Arabis Aubrieta','flat',.13,.035,'C9B4D7',leaf='tiny',petals=4,count=8,habit='mat')
add('Cerastium','star',.12,.035,'F2EDE2',leaf='lance',petals=5,count=8,habit='mat',foliage='BFCAB7')
add('Arenaria','flat',.1,.035,'F0EBDD',leaf='tiny',count=8,habit='mat')
add('Anacyclus','daisy',.14,.055,'F1E9DF',leaf='thread',petals=12,count=6,habit='mat')
add('Antennaria','cotton',.16,.025,'E5D5D6',leaf='lance',count=8,habit='mat',foliage='BFCBB8')
add('Potentilla Waldsteinia','flat',.12,.035,'E6D181',leaf='trifoliate',count=7,habit='mat')
add('Erigeron','daisy',.2,.04,'E4CED8',petals=14,count=7,habit='mat')
add('Mazus','snap',.07,.025,'BFB4D8',leaf='tiny',count=8,habit='mat')
add('Isotoma','star',.055,.025,'BDD1E0',leaf='tiny',count=8,habit='mat')
add('Leptinella','foliage',.045,.015,'C9C997',leaf='pinnate',count=10,habit='mat')
add('Dymondia','daisy',.065,.025,'E4D17F',leaf='lance',petals=12,count=7,habit='mat',foliage='B6C6B4')
add('Dichondra','foliage',.055,.02,'D0D9AD',leaf='kidney',count=10,habit='mat')
add('Sagina','star',.045,.015,'F2ECDE',leaf='tiny',count=9,habit='moss')
add('Scleranthus','foliage',.055,.01,'B4C78E',leaf='needle',count=10,habit='moss')
add('Ajuga','tube-spike',.16,.024,'AAB9D7',leaf='oval',count=7,habit='mat',foliage='98AF9B')
add('Ophiopogon Liriope','grass-flower',.22,.02,'BDB4D1',leaf='blade',count=6,habit='grass')
add('Pachysandra','spike',.2,.02,'EBE7D8',leaf='whorled',count=7,habit='mat')
add('Epimedium','epimedium',.23,.035,'E9D7B7',leaf='trifoliate',count=6,habit='mat')
add('Lamium Lamiastrum','snap',.17,.03,'D9B4D0',leaf='heart',count=8,habit='mat',spotted=True)
add('Galium','star',.18,.025,'F2EDDF',leaf='whorled',petals=4,count=7,habit='mat')
add('Glechoma','snap',.10,.023,'B8B6D6',leaf='kidney',count=8,habit='mat')
add('Asarum','foliage',.12,.028,'9DAF98',leaf='heart',count=7,habit='mat')
add('Tiarella','airy',.28,.021,'EDE6DF',leaf='lobed',count=6,habit='mat')
add('Fragaria','strawberry',.12,.025,'F1EBDD',leaf='trifoliate',count=7,habit='mat')
add('Oxalis','flat',.10,.032,'E7D7E0',leaf='clover',count=7,habit='mat')
add('Mitchella','berry',.08,.02,'F2EADD',leaf='oval',count=8,habit='mat')
add('Cornus','dogwood',.14,.045,'F1ECDB',leaf='whorled',petals=4,count=6,habit='mat')
add('Gaultheria','berry',.13,.025,'F0E7D9',leaf='oval',count=7,habit='mat')
add('Houttuynia','flat',.2,.035,'F0ECDD',leaf='heart',petals=4,count=7,habit='mat')
add('Lysimachia','star',.07,.028,'E8D17D',leaf='round',count=8,habit='mat')
add('Vinca','pinwheel',.12,.045,'AEB9DC',count=7,habit='mat')
add('Hedera','foliage',.14,.02,'B7C99D',leaf='ivy',count=10,habit='woody-mat')
add('Euonymus','berry',.18,.02,'E4C4BD',leaf='oval',count=9,habit='woody-mat',foliage='9DB58E')
add('Cotoneaster','berry',.3,.02,'EDDACD',leaf='tiny',count=9,habit='woody-mat')
add('Juniperus Microbiota Thuja','foliage',.27,.02,'97B7A6',leaf='scale',count=9,habit='conifer-mat',foliage='9AB8A3')
add('Lonicera','berry',.25,.025,'E7DDC0',leaf='tiny',count=8,habit='woody-mat')
add('Ceanothus','corymb',.25,.02,'A9BCD8',leaf='tiny',count=9,habit='woody-mat')
add('Arctostaphylos','berry',.15,.025,'EDC9CE',leaf='oval',count=9,habit='woody-mat')
add('Mahonia','berry',.23,.025,'E6D17B',leaf='pinnate',count=8,habit='woody-mat')
add('Rhus','berry',.4,.02,'D6AD9F',leaf='trifoliate',count=9,habit='woody-mat')
add('Prunus','flat',.28,.035,'E9D9DB',petals=5,count=9,habit='woody-mat')
add('Pittosporum','corymb',.4,.025,'E5D9B7',leaf='whorled',count=8,habit='woody-mat')
add('Rubus','berry',.17,.03,'EDE7D9',leaf='lobed',count=9,habit='woody-mat')
add('Festuca','grass',.24,.02,'C4C8B6',leaf='blade',count=7,habit='grass',foliage='A4BECA')
add('Hakonechloa','grass',.32,.02,'D4CFAE',leaf='blade',count=6,habit='grass',foliage='C6CE8E')
add('Carex','grass',.28,.02,'D1C6A5',leaf='blade',count=6,habit='grass')
add('Acorus','grass',.22,.02,'C6D19C',leaf='sword',count=7,habit='grass')
add('Juncus','rush',.35,.02,'BDAE87',leaf='needle',count=8,habit='grass')
add('Luzula','grass',.26,.025,'C9BD96',leaf='blade',count=7,habit='grass')
add('Agrostis Zoysia','grass',.07,.01,'C1CB9B',leaf='blade',count=12,habit='grass')
add('Pleioblastus Sasa','bamboo',.4,.02,'C5D1AE',leaf='lance',count=7,habit='bamboo')
add('Adiantum Dryopteris Polystichum Matteuccia Osmunda Athyrium Thelypteris','fern',.42,.02,'C5D7AD',leaf='fern',count=7,habit='fern')
add('Asplenium','hartfern',.35,.02,'C1D3A6',leaf='blade',count=8,habit='fern')
add('Myosotis','star',.18,.022,'AFCBDF',petals=5,count=7,habit='mat')
add('Hydrocotyle Centella','foliage',.12,.02,'C4D1A7',leaf='peltate',count=9,habit='mat')
add('Parnassia','flat',.2,.045,'EDEBDD',leaf='heart',petals=5,count=5)
add('Sphagnum','foliage',.045,.01,'D2CBA4',leaf='needle',count=12,habit='moss')
add('Typha','cattail',.65,.045,'B89E7D',leaf='sword',count=4,habit='wet')
add('Thalia','panicle',1.0,.035,'BEAFCA',leaf='large-oval',count=3,habit='wet')
add('Nymphoides','water-flower',.06,.045,'E4D075',leaf='notched-pad',count=7,habit='water')
add('Marsilea','foliage',.10,.02,'B8CBA0',leaf='fourleaf',count=10,habit='water')

SPECIES={
'Hydrangea macrophylla':dict(size=.052),
'Cosmos sulphureus':dict(color='E9C477',h=.72),
'Tagetes patula':dict(h=.28,size=.075,color='DAAD75'),
'Calibrachoa x hybrida':dict(h=.17,size=.055,count=8),
'Viola cornuta':dict(size=.045,h=.16,color='D2C1E1'),
'Viola mandshurica':dict(size=.04,h=.14,color='BAAFD2'),
'Viola rossii':dict(size=.04,h=.16,leaf='heart'),
'Impatiens balsamina':dict(h=.6,form='snap',leaf='lance'),
'Impatiens hawkeri':dict(leaf='lance',foliage='8EAB90'),
'Celosia argentea var cristata':dict(form='crest',size=.13),
'Celosia argentea var plumosa':dict(form='plume',color='E3BC9A'),
'Salvia splendens':dict(color='DAA49D'),
'Salvia farinacea':dict(color='AAB7D8',h=.45),
'Salvia greggii':dict(form='snap',color='D8ADB8',h=.55),
'Salvia rosmarinus prostrate':dict(h=.2,habit='woody-mat',leaf='needle',color='ACC1DB',form='snap',count=9),
'Lobelia erinus':dict(h=.13,count=8,habit='mat'),
'Lobelia cardinalis':dict(h=.75,form='lobelia-spike',color='D7A49D',leaf='lance',count=3),
'Lobelia sessilifolia':dict(h=.65,form='lobelia-spike',color='B2B1D8',count=3),
'Papaver rhoeas':dict(color='DFA59D',center='9C8585'),
'Eschscholzia californica':dict(h=.3,color='E4C477',size=.085),
'Echinacea pallida':dict(color='D9BCCF',droop=True,petals=11),
'Rudbeckia hirta':dict(h=.5,size=.105),
'Coreopsis verticillata':dict(h=.4,size=.065,leaf='thread'),
'Aster alpinus':dict(h=.2,size=.06),
'Phlox subulata':dict(h=.09,size=.03,form='star',habit='mat',leaf='needle',count=8),
'Phlox stolonifera':dict(h=.14,size=.035,form='star',habit='mat',count=8),
'Phlox divaricata':dict(h=.28,color='B5C1DE'),
'Dianthus caryophyllus':dict(form='double',size=.08,petals=10,h=.45),
'Dianthus barbatus':dict(form='corymb',h=.4,size=.032),
'Dianthus superbus var longicalycinus':dict(h=.4,size=.075,fringe=True),
'Dianthus deltoides':dict(h=.12,size=.032,habit='mat'),
'Achillea tomentosa':dict(h=.13,habit='mat',color='E6D17A',leaf='pinnate',foliage='B8C6AE'),
'Campanula carpatica':dict(h=.18,size=.065),
'Campanula lactiflora':dict(h=.7,form='panicle',size=.045),
'Campanula punctata':dict(h=.45,spotted=True,color='E4C9D1'),
'Campanula takesimana':dict(h=.4,spotted=True,color='D8C5D2',leaf='heart'),
'Geranium cinereum':dict(h=.12,habit='mat',color='DABAD6'),
'Geranium dalmaticum':dict(h=.14,habit='mat',color='E2C6D2'),
'Primula japonica':dict(form='tier-umbel',h=.5,size=.04),
'Anemone hupehensis':dict(h=.65,color='E5D1DB'),
'Anemone blanda':dict(h=.13,color='B9BDE0',petals=10),
'Anemone raddeana':dict(h=.17,petals=9,color='F0EBE3'),
'Lilium lancifolium':dict(droop=True,spotted=True,color='DDB384'),
'Lilium amabile':dict(h=.55,droop=True,color='DCB27D',spotted=True),
'Lilium tsingtauense':dict(h=.65,droop=False,color='E3BB85',spotted=True),
'Lilium cernuum':dict(h=.55,droop=True,color='DABED8'),
'Iris reticulata':dict(h=.15,size=.085),
'Iris ensata':dict(h=.65,color='B4ADCE',size=.15),
'Iris laevigata':dict(h=.58,color='ADB9DC',size=.125),
'Iris koreana':dict(h=.2,color='E4D488',size=.07),
'Iris sanguinea':dict(h=.5,color='A5B4D9'),
'Filipendula glaberrima':dict(color='E7C6D6',h=.65),
'Phedimus takesimensis':dict(h=.17,leaf='succulent',habit='mat'),
'Phedimus spurius':dict(h=.09,color='DBB7C8',habit='succulent'),
'Sedum album':dict(h=.065,color='EEE9DF',foliage='A5BAA0'),
'Sedum acre':dict(h=.055,color='E9D67E'),
'Sedum sarmentosum':dict(h=.08,leaf='succulent',foliage='BAD19E'),
'Sedum oryzifolium':dict(h=.055,foliage='AEC49D'),
'Delosperma nubigenum':dict(color='E4D379',h=.07),
'Saxifraga stolonifera':dict(form='saxifrage',habit='mat',h=.24,foliage='A5B59C'),
'Patrinia villosa':dict(color='EFEBDD'),
'Gentiana zollingeri':dict(h=.12,size=.035,count=5),
'Hydrangea paniculata':dict(form='hydrangea-panicle',h=1.35,color='E9E3D0'),
'Hydrangea arborescens':dict(color='E5E7D6',size=.048),
'Rhododendron yedoense var poukhanense':dict(color='D6ADD0',h=.85),
'Rhododendron simsii':dict(color='DAA9BD',h=.65),
'Spiraea japonica':dict(h=.6,color='E1B6C9'),
'Viburnum carlesii':dict(color='E8D6DA',size=.03),
'Viburnum opulus cultivars':dict(color='E9EADA',size=.035),
'Camellia japonica':dict(color='D9A9B5',size=.115),
'Hibiscus syriacus':dict(h=1.4,habit='shrub',size=.115,color='D4BED6',leaf='lobed',count=7),
'Rosa rugosa':dict(form='flat',petals=5,color='DFAFC6',h=.8,size=.11),
'Rosa groundcover cultivars':dict(h=.25,habit='woody-mat',size=.06,count=9),
'Rhus aromatica Gro-Low':dict(h=.25,count=10,foliage='B7BD94'),
'Cotoneaster horizontalis':dict(h=.35,count=10,leaf='tiny',herringbone=True),
'Cotoneaster microphyllus':dict(h=.2,count=10,size=.013),
'Ophiopogon planiscapus':dict(foliage='718579',h=.18),
'Liriope muscari':dict(h=.33,color='BDB1D0'),
'Liriope spicata':dict(h=.25,color='CDBFD8'),
'Lamiastrum galeobdolon':dict(color='E6D596'),
'Fragaria chiloensis':dict(h=.1,foliage='9DB498'),
'Arabis caucasica':dict(color='F0EADF'),
'Gypsophila repens':dict(h=.09,habit='mat',size=.018,count=7),
'Veronica prostrata':dict(h=.11,habit='mat',size=.018,count=7),
'Polystichum polyblepharum':dict(h=.45,foliage='93B090'),
'Athyrium niponicum':dict(h=.3,foliage='B7C7C0'),
'Dryopteris erythrosora':dict(h=.38,foliage='C5B59A'),
'Matteuccia struthiopteris':dict(h=.65,count=6),
'Adiantum pedatum':dict(h=.3,leaf='fan-fern',count=7),
'Osmunda japonica':dict(h=.55,foliage='A9BE9D'),
'Asplenium scolopendrium':dict(h=.32),
'Carex oshimensis':dict(foliage='D5CFA7',h=.24),
'Carex conica':dict(h=.16),
'Carex pensylvanica':dict(h=.18),
'Carex flacca':dict(h=.2,foliage='A6C2BD'),
'Carex laxiculmis':dict(h=.24,foliage='ACC4BD'),
'Carex wetland species':dict(h=.6),
'Juncus low species':dict(h=.18),
'Zoysia tenuifolia':dict(h=.055),
'Sasa veitchii':dict(h=.5,spotted=True),
'Hydrocotyle vulgaris':dict(h=.12,leaf='peltate'),
'Centella asiatica':dict(h=.075,leaf='kidney'),
'Ranunculus repens':dict(h=.12,form='flat',petals=5,color='E6D174',habit='mat',size=.035),
}

def profile(s):
    genus=s['scientificName'].split()[0]
    if genus not in PROFILES:raise ValueError(('Missing explicit genus profile',s))
    p=PROFILES[genus].copy();p.update(SPECIES.get(s['scientificName'],{}))
    p.setdefault('habit','clump');p.setdefault('foliage','9FBC98');p.setdefault('center','DEC77F')
    # Spread and stage vary between species as well as the two structural variants.
    digest=hashlib.sha256(s['scientificName'].encode()).digest()
    p['speciesSpread']=.9+(digest[0]/255)*.22
    p['seed']=int.from_bytes(digest[:4],'little')
    p['signature']=f"{p['habit']} / {p['form']} / {p['leaf']} 잎 / {p['petals']}갈래 기본 화피"
    if p['form'] in ['foliage','fern','hartfern','bamboo','grass','rush','cattail']:p['signature']=f"{p['habit']} / {p['form']} / {p['leaf']} 잎"
    if p.get('droop'):p['signature']+=' / 아래로 향한 꽃'
    if p.get('spotted'):p['signature']+=' / 특징적 반점'
    return p

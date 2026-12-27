"""Собирает автономную витрину из шаблонов приложения на вымышленных данных."""
from pathlib import Path
from datetime import datetime
import re
from jinja2 import Environment, FileSystemLoader

from spotify_yandex.linking import ПРЕДУПРЕЖДЕНИЕ
from spotify_yandex.matching import label
from spotify_yandex.web.sync import NAMES

root = Path(__file__).resolve().parents[1]
env = Environment(loader=FileSystemLoader(root/'src/spotify_yandex/templates'), autoescape=True)
def screen(name, **values):
    page = env.get_template(name+'.html').render(**values)
    html = page.split('<body',1)[1].split('>',1)[1].split('</body>')[0]
    if name not in ("index","sync"):
        html = re.sub(r'<script>.*?</script>', '', html, flags=re.S)
    return '<template>'+html+'</template>'

def track(i, version=''):
    return dict(id=str(i),artists=['Северный свет'], title='Между нами', version=version,ms=196000)
def row(i,status,title,artist):
    return dict(source=str(i),status=status,track=dict(track(i),title=title,artists=[artist]),
                candidates=[track(i),track(12,'Live')] if status=='review' else [],target=None)

rows=[row(1,'review','Между нами','Северный свет'),row(2,'ready','Город спит','Ночной автобус'),
      row(3,'ready','Море внутри','Апрель'),row(4,'existing','Воздух','Контур'),row(5,'missing','Свет','Дельта')]
run = dict(id=1,phase='plan',created=datetime(2027,1,5,12,30))
side = dict(state='connected',granted_at='05.01.27',last_used_at='05.01.27')
screens = [
    screen('index'),screen('connections',источник=dict(подключено=True,объяснение='Подключено.'),приёмник=dict(подключено=False,объяснение='Не подключено.')),
    screen('target_warning',пункты=ПРЕДУПРЕЖДЕНИЕ),screen('target_code',код='demo1234',адрес='#'),
    screen('sync',source=dict(library_read=True),target=True,history=[run],run=run,cfg=dict(imported=True,minutes=30),rows=rows,names=NAMES,label=label,editable=True),
    screen('admin_accesses',строки=[dict(account_id='demo-01',source=side,target=side)])]
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Пульс · Дизайн 2027</title><style>
body{margin:0 auto;max-width:1180px;font:14px var(--font-sans,Arial,sans-serif);color:var(--foreground,#282635)}
nav{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0 12px}
nav button,nav select{border:1px solid var(--border,#bbb);background:var(--secondary,#eee);border-radius:24px;padding:10px 13px;color:var(--foreground,#222);font:600 13px Arial;cursor:pointer}
nav [aria-pressed=true]{background:var(--foreground,#18171e);color:var(--background,#fff)}
nav select{margin-left:auto}#screen{border-radius:var(--radius,18px);overflow:hidden}
@media(max-width:500px){nav select{width:100%}nav button{flex:1;padding:10px 5px}}
"""+env.get_template('style.css').render()+"""</style>
<nav aria-label="Концепция"><button>Пульс</button><button>Воздух</button><button>Рейв</button>
<select aria-label="Экран"><option>01 · Главная</option><option>02 · Подключения</option><option>03 · Доступ</option><option>04 · Код Яндекса</option><option>05 · Перенос и история</option><option>06 · Админка</option></select></nav>
<div id="screen"></div>
"""+''.join(screens)+"""
<p style="font-size:12px;opacity:.8">Демо · Данные вымышлены. Кнопки переключают экраны без входа и записи.</p>
<script>
const host=document.getElementById('screen'), menu=document.querySelector('nav select'), buttons=document.querySelectorAll('nav button')
let look=0
function show(n){
  menu.selectedIndex=n
  const scene=document.querySelectorAll('template')[n].content.cloneNode(true)
  scene.querySelector('.deck').dataset.look=['pulse','library','studio'][look]
  host.replaceChildren(scene)
  buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===look)))
}
buttons.forEach((b,i)=>b.onclick=()=>{look=i;show(menu.selectedIndex)})
menu.onchange=()=>show(menu.selectedIndex)
host.onclick=e=>{
  const a=e.target.closest('a'); if(!a)return
  e.preventDefault()
  show(({'/':0,'/login':1,'/connections':1,'/connections/target/warning':2,'#':4,'/sync':4})[a.getAttribute('href')]??4)
}
host.onsubmit=e=>{
 e.preventDefault()
 const form=e.target
 if(menu.selectedIndex===4){
  const button=e.submitter
  if(button.value==='choose'){const sel=form.querySelector('select');form.replaceWith(sel.selectedOptions[0].textContent)}
  else{button.textContent='Готово · демо';button.disabled=true}
 }else show(menu.selectedIndex===2?3:0)
}
show(0)
</script></html>"""
(root/'prototypes/design-2027.html').write_text(html,encoding='utf-8')

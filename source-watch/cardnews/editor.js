'use strict';
const $ = id => document.getElementById(id);
const frame = $('frame'), card = $('card'), status = $('status');
const token = document.querySelector('meta[name="card-token"]').content;
let cards, defaults, index = 0, selected = 1, history = [], scale = 1;
let changed = false;
const chart = new Image();
chart.className = "dimension-chart";
chart.alt = "디지털 화면 가로와 높이의 4대 1 비율 도표";
chart.src = "/cardnews/dimensions.svg";
const say = message => { status.textContent = message; };
const snapshot = () => {
  history.push({cards: structuredClone(cards), index, selected});
  if (history.length > 80) history.shift();
  changed = true;
};
const current = () => cards[index].boxes[selected];
const styleText = (el, b) => Object.assign(el.style, {
  fontSize: b.size + 'px', color: b.color, fontWeight: b.weight, textAlign: b.align
});
function dimensions() {
  scale = frame.clientWidth / 1080;
  card.style.transform = 'scale(' + scale + ')';
}
new ResizeObserver(dimensions).observe(frame);
function syncControls() {
  const b = current();
  $('box').value = selected;
  for (const key of ['size','color','weight','align']) $(key).value = b[key];
}
function select(i) {
  selected = i;
  [...card.querySelectorAll(".box")].forEach((el,j) => el.classList.toggle('selected',j === i));
  syncControls();
}
function render() {
  card.replaceChildren();
  $('box').replaceChildren();
  const data = cards[index];
  card.style.backgroundColor = data.background;
  data.boxes.forEach((b,i) => {
    $('box').add(new Option(b.id,i));
    const el = document.createElement('div');
    el.className = 'box';
    Object.assign(el.style,{left:b.x+'px',top:b.y+'px',width:b.w+'px'});
    const copy = document.createElement('div');
    copy.className = 'copy';
    copy.contentEditable = 'plaintext-only';
    copy.setAttribute('role','textbox');
    copy.setAttribute('aria-label',b.id);
    copy.setAttribute('aria-multiline','true');
    copy.spellcheck = false;
    copy.textContent = b.text;
    styleText(copy,b);
    copy.addEventListener('focus',() => select(i));
    let firstEdit = true;
    copy.addEventListener('beforeinput',e => {
      if (e.inputType === 'historyUndo' || e.inputType === 'historyRedo') {
        e.preventDefault();
        if (e.inputType === 'historyUndo') undo();
        return;
      }
      if (firstEdit) { snapshot(); firstEdit = false; }
    });
    copy.addEventListener('input',() => {
      b.text = copy.innerText;
      changed = true;
    });
    copy.addEventListener('blur',() => { firstEdit = true; });
    el.append(copy);
    for (const [name,symbol,label] of [['move','✥','위치 이동'],['resize','↔','너비 조절']]) {
      const handle = document.createElement('button');
      handle.className = 'handle '+name;
      handle.textContent = symbol;
      handle.setAttribute('aria-label',label);
      handle.addEventListener('pointerdown',e => {
        e.preventDefault();
        select(i);
        snapshot();
        const from = {x:e.clientX,y:e.clientY,bx:b.x,by:b.y,bw:b.w};
        handle.setPointerCapture(e.pointerId);
        handle.onpointermove = m => {
          const dx = Math.round((m.clientX-from.x)/scale), dy = Math.round((m.clientY-from.y)/scale);
          if (name === 'move') {
            b.x = Math.max(0,Math.min(1080-b.w,from.bx+dx));
            b.y = Math.max(0,Math.min(1920-el.offsetHeight,from.by+dy));
            el.style.left = b.x+'px'; el.style.top = b.y+'px';
          } else {
            b.w = Math.max(140,Math.min(1080-b.x,from.bw+dx));
            el.style.width = b.w+'px';
          }
        };
        handle.onlostpointercapture = () => { handle.onpointermove = null; };
      });
      el.append(handle);
    }
    card.append(el);
  });
  if (index === 3) card.append(chart);
  $('counter').textContent = (index+1)+' / '+cards.length;
  $('prev').disabled = index === 0;
  $('next').disabled = index === cards.length-1;
  select(Math.min(selected,data.boxes.length-1));
  dimensions();
}
$('box').onchange = e => select(Number(e.target.value));
for (const key of ['size','color','weight','align']) $(key).onchange = e => {
  if (!cards) return;
  if (key === 'size' && !e.target.value) { syncControls(); return; }
  const val = key === 'size' ? Math.max(18,Math.min(220,Math.round(Number(e.target.value)))) :
    key === 'weight' ? Number(e.target.value) : e.target.value;
  snapshot(); current()[key] = val;
  styleText(card.children[selected].firstElementChild,current());
  syncControls();
};
function navigate(step) {
  if (!cards || index+step<0 || index+step>=cards.length) return;
  index += step; selected = 1; render();
}
$('prev').onclick = () => navigate(-1);
$('next').onclick = () => navigate(1);
let swipe;
frame.addEventListener('touchstart',e => {
  swipe = e.target.closest('.handle,.copy') ? null : [e.touches[0].clientX,e.touches[0].clientY];
},{passive:true});
frame.addEventListener('touchend',e => {
  if (!swipe) return;
  const dx=e.changedTouches[0].clientX-swipe[0],dy=e.changedTouches[0].clientY-swipe[1];
  if (Math.abs(dx)>55 && Math.abs(dx)>Math.abs(dy)*1.5) navigate(dx<0?1:-1);
  swipe=null;
},{passive:true});
function undo() {
  const last = history.pop();
  if (!last) { say('되돌릴 변경이 없습니다.'); return; }
  ({cards,index,selected} = last); changed = true; render(); say('변경을 되돌렸습니다.');
}
$('undo').onclick = undo;
$('reset').onclick = () => {
  if (!cards || !confirm('네 장 모두 처음 배치와 문구로 되돌릴까요?')) return;
  snapshot(); cards=structuredClone(defaults); render(); say('초기 배치로 돌아갔습니다. 저장하면 파일에 반영됩니다.');
};
$('save').onclick = async () => {
  if (!cards) return;
  try {
    $('save').disabled = true;
    const body=JSON.stringify({cards});
    const resp = await fetch('/cardnews/state.json', {
      method:'POST',mode:'same-origin',headers:{'Content-Type':'application/json','X-Card-Token':token},body
    });
    if (!resp.ok) throw new Error('저장하지 못했습니다 ('+resp.status+').');
    changed = body !== JSON.stringify({cards});
    say('실습실 파일에 저장했습니다.');
  } catch (e) { say(e.message); } finally { $('save').disabled=false; }
};
function wrap(ctx,text,width) {
  return text.split('\n').flatMap(paragraph => {
    const lines=[]; let line='';
    for (const ch of paragraph) {
      if (line && ctx.measureText(line+ch).width>width) { lines.push(line); line=ch; }
      else line+=ch;
    }
    return [...lines,line];
  });
}
$('png').onclick = async () => {
  if (!cards) return;
  try {
    await document.fonts.ready;
    const page=index, data=cards[page], canvas=document.createElement('canvas');
    canvas.width=1080; canvas.height=1920;
    const ctx=canvas.getContext('2d');
    ctx.fillStyle=data.background; ctx.fillRect(0,0,1080,1920);
    if (page === 3) { await chart.decode(); ctx.drawImage(chart,84,1250,592,154); }
    for (const b of data.boxes) {
      ctx.font=b.weight+' '+b.size+'px system-ui, sans-serif';
      ctx.fillStyle=b.color;
      ctx.textAlign=b.align;
      ctx.textBaseline='alphabetic';
      const m=ctx.measureText('한Ag');
      const line=b.size*1.23;
      const baseline=(line-(m.fontBoundingBoxAscent+m.fontBoundingBoxDescent))/2+m.fontBoundingBoxAscent;
      const x=b.x+({left:0,center:b.w/2,right:b.w}[b.align]);
      ctx.save();
      ctx.beginPath(); ctx.rect(b.x,0,b.w,1920); ctx.clip();
      wrap(ctx,b.text,b.w).forEach((text,i)=>ctx.fillText(text,x,b.y+baseline+i*line));
      ctx.restore();
    }
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
    if (!blob) throw new Error('PNG를 만들지 못했습니다.');
    const uri=URL.createObjectURL(blob), link=document.createElement('a');
    link.href=uri; link.download='nyangsroom-myeongdong-'+(page+1)+'.png';
    link.click(); setTimeout(()=>URL.revokeObjectURL(uri),30000);
    say('1080 × 1920 PNG를 만들었습니다.');
  } catch (e) { say(e.message); }
};
window.addEventListener('beforeunload',e=>{if(changed){e.preventDefault();e.returnValue='';}});
(async () => {
  try {
    const [a,b]=await Promise.all(['/cardnews/defaults.json','/cardnews/state.json'].map(path=>fetch(path,{cache:'no-store'})));
    if (!a.ok || !b.ok) throw new Error('카드 파일을 열 수 없습니다.');
    defaults=await a.json(); cards=(await b.json()).cards;
    render();
  } catch(e){say(e.message);}
})();

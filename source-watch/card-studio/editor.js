'use strict';
const $=id=>document.getElementById(id), W=1080,H=1350;
let doc, index=0, selected=0, undo=[], scale=1, dirty=false, busy=false;
const card=()=>doc.cards[index], layer=()=>card().layers[selected], say=s=>$('status').textContent=s;
const clone=v=>structuredClone(v);
const mark=()=>{undo.push({doc:clone(doc),index,selected}); if(undo.length>60)undo.shift(); dirty=true;};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,Math.round(v)));
const text=(content,x,y,w,size,extra={})=>({type:'text',content,x,y,w,size,font:'sans-serif',color:'#f4f4ef',weight:700,align:'left',...extra});
const fresh=()=>({title:'',source:'',cards:Array.from({length:4},(_,i)=>({bg:'#18323d',layers:[text(i?'소제목':'카드뉴스 제목',72,160,930,96),text('본문을 입력하세요.',72,440,930,54,{weight:400})]}))});
async function api(url,options={}) {
  const r=await fetch('/admin/api/'+url,{cache:'no-store',...options,headers:{'X-Studio-Action':'1',...options.headers}});
  if (r.status===401) throw Error('로그인이 끝났습니다. 관리자 화면에서 다시 로그인해 주세요.');
  if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||('처리하지 못했습니다 ('+r.status+').'));
  return r;
}
function changeScale(){scale=$('viewport').clientWidth/W;$('card').style.transform='scale('+scale+')';}
new ResizeObserver(changeScale).observe($('viewport'));
function style(el,b){Object.assign(el.style,{fontFamily:b.font,fontSize:b.size+'px',color:b.color,fontWeight:b.weight,textAlign:b.align});}
function controls(){
  $('layer').value=selected; const b=layer();
  $('textStyle').disabled=!b||b.type!=='text'; $('remove').disabled=!b;
  if(b?.type==='text') for(const k of ['font','size','color','weight','align'])$(k).value=b[k];
}
function choose(i){selected=i;[...$('card').children].forEach((n,j)=>n.classList.toggle('selected',j===i));controls();}
function render(){
  $('articleTitle').value=doc.title;$('sourceUrl').value=doc.source;$('background').value=card().bg;
  $('count').textContent=(index+1)+' / '+doc.cards.length;
  $('prev').disabled=$('earlier').disabled=index===0;
  $('next').disabled=$('later').disabled=index===doc.cards.length-1;
  $('layer').replaceChildren();$('card').replaceChildren();$('card').style.background=card().bg;
  card().layers.forEach((b,i)=>{
    $('layer').add(new Option((i+1)+'. '+(b.type==='image'?'이미지':b.content.slice(0,28)||'글자'),i));
    const el=document.createElement('div');el.className='item';
    Object.assign(el.style,{left:b.x+'px',top:b.y+'px',width:b.w+'px'});
    if(b.type==='image'){
      el.style.height=b.h+'px';
      const img=new Image();img.src='/admin/api/media/'+b.media;img.alt='카드 이미지';el.append(img);
      el.onclick=()=>choose(i);
    }else{
      const copy=document.createElement('div');
      copy.className='copy';copy.contentEditable='plaintext-only';copy.role='textbox';
      copy.setAttribute('aria-label','글자 '+(i+1));
      copy.textContent=b.content;style(copy,b);
      copy.onfocus=()=>choose(i);
      let first=true;
      copy.onbeforeinput=e=>{
        if(e.inputType==='historyUndo'){e.preventDefault();restore();return;}
        if(first){mark();first=false;}
      };
      copy.oninput=()=>{b.content=copy.innerText;dirty=true;};
      copy.onblur=()=>{first=true;};
      el.append(copy);
    }
    for(const [kind,label,symbol] of [['move','요소 이동','✥'],['resize','요소 크기','↘']]){
      const h=document.createElement('button');h.type='button';h.className='handle '+kind;h.textContent=symbol;h.setAttribute('aria-label',label);
      h.onpointerdown=e=>{
        e.preventDefault();e.stopPropagation();choose(i);mark();
        const o={x:b.x,y:b.y,w:b.w,h:b.h,cx:e.clientX,cy:e.clientY};h.setPointerCapture(e.pointerId);
        h.onpointermove=m=>{
          const dx=(m.clientX-o.cx)/scale,dy=(m.clientY-o.cy)/scale;
          if(kind==='move'){
            b.x=clamp(o.x+dx,0,W-b.w);b.y=clamp(o.y+dy,0,Math.max(0,H-el.offsetHeight));
            el.style.left=b.x+'px';el.style.top=b.y+'px';
          }else{
            b.w=clamp(o.w+dx,80,W-b.x);el.style.width=b.w+'px';
            if(b.type==='image'){b.h=clamp(o.h+dy,60,H-b.y);el.style.height=b.h+'px';}
            else if(el.offsetHeight>H-b.y){b.w=o.w;el.style.width=b.w+'px';}
          }
        };
        h.onlostpointercapture=()=>{h.onpointermove=null;};
      };el.append(h);
    }
    $('card').append(el);
  });
  choose(card().layers.length?Math.max(0,Math.min(selected,card().layers.length-1)):-1);
  changeScale();
}
function restore(){
  const last=undo.pop();if(!last)return say('되돌릴 변경이 없습니다.');
  ({doc,index,selected}=last);dirty=true;render();say('변경을 되돌렸습니다.');
}
$('undo').onclick=restore;
for(const [id,k] of [['articleTitle','title'],['sourceUrl','source']]) $(id).onchange=e=>{mark();doc[k]=e.target.value.trim();};
$('background').onchange=e=>{mark();card().bg=e.target.value;render();};
$('layer').onchange=e=>choose(Number(e.target.value));
for(const k of ['font','size','color','weight','align'])$(k).onchange=e=>{
  const b=layer();if(!b||b.type!=='text')return;
  mark();b[k]=k==='size'?clamp(Number(e.target.value),16,180):k==='weight'?Number(e.target.value):e.target.value;render();
};
function nav(step,move){
  if(index+step<0||index+step>=doc.cards.length)return;
  if(move){mark();[doc.cards[index],doc.cards[index+step]]=[doc.cards[index+step],doc.cards[index]];}
  index+=step;selected=0;render();
}
for(const [id,step,move] of [['prev',-1,false],['next',1,false],['earlier',-1,true],['later',1,true]])$(id).onclick=()=>nav(step,move);
$('fresh').onclick=()=>{if(!confirm('현재 편집 화면을 새 카드 네 장으로 바꿀까요?'))return;mark();doc=fresh();index=selected=0;render();};
$('legacy').onclick=async()=>run(async()=>{
  if(!confirm('기존 카드 네 장을 편집 화면에 불러올까요?'))return;
  const data=await(await api('legacy')).json();mark();doc=data;index=selected=0;render();say('기존 편집 가능한 카드를 불러왔습니다.');
});
$('text').onclick=()=>{if(card().layers.length>=20)return say('한 장에 최대 20개 요소를 넣을 수 있습니다.');mark();card().layers.push(text('새 글자',70,790,850,58));selected=card().layers.length-1;render();};
$('remove').onclick=()=>{if(!layer())return;mark();card().layers.splice(selected,1);render();};
async function run(work){if(!doc||busy)return;busy=true;try{await work();}catch(e){say(e.message);}finally{busy=false;}}
async function upload(file,flat) {
  if(!file)return;
  if(file.size>5*1024*1024)throw Error('이미지는 5MB 이하로 올려 주세요.');
  const img=await createImageBitmap(file);const ratio=img.width/img.height;img.close();
  const here=index, target=layer();
  const result=await(await api('media',{method:'POST',body:file})).json();
  mark(); const layers=doc.cards[here].layers;
  if(!flat&&target?.type==='image')target.media=result.id;
  else{
    let w=flat?W:660,h=flat?H:Math.min(650,Math.max(120,Math.round(w/ratio)));
    const b={type:'image',media:result.id,x:flat?0:70,y:flat?0:420,w,h};
    if(flat){layers.unshift(b);selected=0;}
    else {layers.push(b);selected=layers.length-1;}
  }
  render();
}
for(const id of ['image','flat'])$(id).onchange=e=>run(async()=>{
  const file=e.target.files[0];e.target.value='';
  if(card().layers.length>=20 && (id==='flat'||layer()?.type!=='image'))throw Error('한 장에 최대 20개 요소를 넣을 수 있습니다.');
  await upload(file,id==='flat');
});
function wrapped(ctx,string,max){
  return string.split('\n').flatMap(p=>{let line='';const lines=[];
    for(const ch of p){if(line&&ctx.measureText(line+ch).width>max){lines.push(line);line='';}line+=ch;}
    return [...lines,line];
  });
}
function layout(ctx,b){
  ctx.font=b.weight+' '+b.size+'px '+b.font;const lines=wrapped(ctx,b.content,b.w), step=b.size*1.18;
  return {lines,step};
}
function validate(){
  const ctx=document.createElement('canvas').getContext('2d');
  doc.cards.forEach((c,i)=>c.layers.forEach(b=>{
    if(b.x+b.w>W||b.y+(b.type==='image'?b.h:(()=>{const l=layout(ctx,b);return l.lines.length*l.step;})())>H)
      throw Error((i+1)+'번 카드에 화면 밖으로 나간 요소가 있습니다. 위치나 글자 크기를 조절해 주세요.');
  }));
}
$('save').onclick=()=>run(async()=>{
  validate();
  if(doc.source&&!/^https?:\/\//i.test(doc.source))throw Error('원문 주소는 http 또는 https로 시작해야 합니다.');
  const body=JSON.stringify(doc);
  await api('document',{method:'PUT',headers:{'Content-Type':'application/json'},body});
  dirty=body!==JSON.stringify(doc);say('카드와 기사 출처를 저장했습니다.');
});
$('delete').onclick=()=>run(async()=>{
  if(!confirm('저장한 카드 편집본을 삭제할까요?'))return;
  await api('document',{method:'DELETE'});doc=fresh();index=selected=0;undo=[];dirty=false;render();say('저장본을 삭제했습니다.');
});
$('png').onclick=()=>run(async()=>{
  validate();const i=index,data=clone(card());
  const canvas=document.createElement('canvas');canvas.width=W;canvas.height=H;const ctx=canvas.getContext('2d');
  ctx.fillStyle=data.bg;ctx.fillRect(0,0,W,H);
  for(const b of data.layers){
    if(b.type==='image'){
      const img=new Image();img.src='/admin/api/media/'+b.media;await img.decode();
      const f=Math.min(b.w/img.width,b.h/img.height),w=img.width*f,h=img.height*f;
      ctx.drawImage(img,b.x+(b.w-w)/2,b.y+(b.h-h)/2,w,h);
    }else{
      const {lines,step}=layout(ctx,b);const m=ctx.measureText('한Ag');
      ctx.fillStyle=b.color;ctx.textAlign=b.align;ctx.textBaseline='alphabetic';
      const baseline=(step-m.fontBoundingBoxAscent-m.fontBoundingBoxDescent)/2+m.fontBoundingBoxAscent;
      const x=b.x+({left:0,center:b.w/2,right:b.w}[b.align]);
      lines.forEach((line,j)=>ctx.fillText(line,x,b.y+baseline+j*step));
    }
  }
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));if(!blob)throw Error('PNG를 만들지 못했습니다.');
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='nyangsroom-card-'+(i+1)+'.png';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  await api('export',{method:'POST',body:blob});await showExports();say('1080 × 1350 PNG를 내려받고 서버에도 보관했습니다.');
});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
(async()=>{try{doc=(await(await api('document')).json())||fresh();render();}catch(e){say(e.message);}})();
async function showExports(){
  const rows=await(await api('exports')).json(), list=$('exports');
  list.replaceChildren(...rows.map(row=>{
    const li=document.createElement('li'),a=document.createElement('a');
    a.href='/admin/api/export/'+row.id;a.download='nyangsroom-'+row.id.slice(0,8)+'.png';
    a.textContent='PNG · '+new Date(row.date).toLocaleString('ko-KR');
    li.append(a);return li;
  }));
}
showExports().catch(()=>{});

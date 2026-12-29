const cookieName='ny_admin';
const encoder=new TextEncoder();
const apiPrefix='/admin/api/';
const cap=12*1024*1024;
const eq=(a,b)=>{
  const x=encoder.encode(a),y=encoder.encode(b);
  let result=x.length^y.length;
  for(let i=0;i<Math.max(x.length,y.length);i++)result|=(x[i]||0)^(y[i]||0);
  return result===0;
};
const hex=b=>[...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('');
async function sign(env,value){
  const key=await crypto.subtle.importKey('raw',encoder.encode(env.ADMIN_PASSWORD),{name:'HMAC',hash:'SHA-256'},false,['sign']);
  return hex(await crypto.subtle.sign('HMAC',key,encoder.encode('ny-studio:'+value)));
}
async function logged(req,env){
  const value=(req.headers.get('Cookie')||'').match(/(?:^|;\s*)ny_admin=(\d+\.[a-f0-9]{32})\.([a-f0-9]{64})(?:;|$)/);
  return !!value && Number(value[1].split('.')[0])>Date.now() && eq(value[2],await sign(env,value[1]));
}
const headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
const json=(body,status=200)=>Response.json(body,{status,headers});
const redirect=(to,value)=>new Response(null,{status:303,headers:{...headers,Location:to,...(value?{'Set-Cookie':value}:{})}});
function cookie(value,age){return cookieName+'='+value+'; Path=/; Max-Age='+age+'; Secure; HttpOnly; SameSite=Strict';}
async function asset(req,env,path,privatePage=false){
  const u=new URL(req.url);u.pathname=path;u.search='';
  const r=await env.ASSETS.fetch(new Request(u,{method:'GET'}));
  if(!privatePage)return r;
  const h=new Headers(r.headers);
  for(const [k,v] of Object.entries(headers))h.set(k,v);
  h.set('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; object-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
  return new Response(r.body,{status:r.status,headers:h});
}
async function limited(req,limit){
  if(Number(req.headers.get('Content-Length'))>limit)throw new Error('파일 또는 입력 크기를 확인해 주세요.');
  if(!req.body)throw new Error('입력 내용이 비어 있습니다.');
  const reader=req.body.getReader(), chunks=[];let size=0;
  for(;;){const {done,value}=await reader.read();if(done)break;
    size+=value.byteLength;if(size>limit){await reader.cancel();throw new Error('파일 또는 입력 크기를 확인해 주세요.');}chunks.push(value);
  }
  const result=new Uint8Array(size);let offset=0;
  for(const c of chunks){result.set(c,offset);offset+=c.byteLength;}
  return result;
}
const decode=bytes=>new TextDecoder('utf-8',{fatal:true}).decode(bytes);
const mime=b=>{
  if(hex(b.slice(0,8))==='89504e470d0a1a0a')return 'image/png';
  if(hex(b.slice(0,3))==='ffd8ff')return 'image/jpeg';
  if(hex(b.slice(0,4))==='52494646'&&hex(b.slice(8,12))==='57454250')return 'image/webp';
};
function validate(d){
  const need=x=>{if(!x)throw new Error('카드 편집 데이터의 형식 또는 위치를 확인해 주세요.');};
  const s=(v,n)=>typeof v==='string'&&v.length<=n;
  const limit=(v,l,h)=>Number.isInteger(v)&&v>=l&&v<=h;
  const color=v=>s(v,7)&&/^#[a-fA-F0-9]{6}$/.test(v);
  need(d&&s(d.title,240)&&s(d.source,2048)&&(!d.source||/^https?:\/\/[^/\s]+/.test(d.source))&&Array.isArray(d.cards)&&d.cards.length===4);
  const media=new Set();
  for(const c of d.cards){
    need(c&&color(c.bg)&&Array.isArray(c.layers)&&c.layers.length<=20);
    for(const b of c.layers){
      need(b&&limit(b.x,0,1000)&&limit(b.y,0,1350)&&limit(b.w,80,1080)&&b.x+b.w<=1080);
      if(b.type==='image'){
        need(s(b.media,32)&&/^[a-f0-9]{32}$/.test(b.media)&&limit(b.h,60,1350)&&b.y+b.h<=1350);
        media.add(b.media);
      }else need(b.type==='text'&&s(b.content,2500)&&color(b.color)&&limit(b.size,16,180)&&['serif','sans-serif','monospace'].includes(b.font)&&[400,700].includes(b.weight)&&['left','center','right'].includes(b.align));
    }
  }
  return media;
}
async function endpoint(req,env,path){
  const m=req.method,n=path.slice(apiPrefix.length);
  if(m!=='GET'&&req.headers.get('X-Studio-Action')!=='1')return json({error:'편집기에서 다시 시도해 주세요.'},403);
  if(n==='document'&&m==='GET'){
    const r=await env.CARD_DB.prepare("SELECT body FROM studio_documents WHERE id = ?").bind('main').first();
    return new Response(r?.body||'null',{headers:{...headers,'Content-Type':'application/json; charset=utf-8'}});
  }
  if(n==='exports'&&m==='GET'){
    const rows=await env.CARD_DB.prepare('SELECT id, date FROM studio_exports ORDER BY date DESC LIMIT 20').all();return json(rows.results||[]);
  }
  if(n==='legacy'&&m==='GET')return asset(req,env,'/_studio/legacy.json',true);
  if(n==='document'&&m==='PUT'){
    const body=decode(await limited(req,700000)), data=JSON.parse(body);
    const keys=validate(data);
    for(const id of keys)if(!await env.CARD_FILES.head('media/'+id))return json({error:'첨부 이미지를 찾을 수 없습니다.'},400);
    await env.CARD_DB.prepare("INSERT INTO studio_documents(id, body) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body, updated_at=CURRENT_TIMESTAMP").bind('main',JSON.stringify(data)).run();
    return json({ok:true});
  }
  if(n==='document'&&m==='DELETE'){
    await env.CARD_DB.prepare("DELETE FROM studio_documents WHERE id = ?").bind('main').run();return json({ok:true});
  }
  if((n==='media'||n==='export')&&m==='POST'){
    const b=await limited(req,n==='export'?cap:5*1024*1024),type=mime(b);
    if(!type||(n==='export'&&type!=='image/png'))return json({error:'JPG, PNG 또는 WebP 파일을 확인해 주세요.'},400);
    const id=crypto.randomUUID().replaceAll('-','');
    await env.CARD_FILES.put(n+'/'+id,b,{httpMetadata:{contentType:type}});
    if(n==='export')await env.CARD_DB.prepare('INSERT INTO studio_exports(id,date) VALUES (?,?)').bind(id,new Date().toISOString()).run();
    return json({id},201);
  }
  if(m==='GET'&&/^(media|export)\/[a-f0-9]{32}$/.test(n)){
    const obj=await env.CARD_FILES.get(n);
    if(!obj)return json({error:'파일을 찾을 수 없습니다.'},404);
    return new Response(obj.body,{headers:{...headers,'Content-Type':obj.httpMetadata.contentType,'Content-Security-Policy':"default-src 'none'"}});
  }
  return json({error:'경로를 찾을 수 없습니다.'},404);
}
export default {async fetch(req,env){
  const u=new URL(req.url),p=u.pathname,m=req.method;
  if(p==='/' && (m==='GET'||m==='HEAD'))return env.ASSETS.fetch(new Request(new URL('/index.html',u),req));
  if(p.startsWith('/_studio'))return new Response('Not found',{status:404});
  if(p==='/studio-assets/style.css'||p==='/studio-assets/editor.js'||p==='/studio-assets/login.js')return env.ASSETS.fetch(req);
  if(p!=='/admin'&&!p.startsWith('/admin/'))return env.ASSETS.fetch(req);
  if(!env.ADMIN_PASSWORD)return json({error:'관리자 연결이 아직 설정되지 않았습니다.'},503);
  if(m==='POST'){
    const origin=req.headers.get('Origin');
    if(origin&&origin!==u.origin)return json({error:'같은 홈페이지에서 다시 시도해 주세요.'},403);
  } else if(m==='PUT'||m==='DELETE'){
    const origin=req.headers.get('Origin');
    if(origin&&origin!==u.origin)return json({error:'같은 홈페이지에서 다시 시도해 주세요.'},403);
  }
  try{
    if(p==='/admin/login'&&m==='POST'){
      const given=new URLSearchParams(decode(await limited(req,2048))).get('password')||'';
      const wantsJson=req.headers.get('Accept')==='application/json';
      if(!eq(given,env.ADMIN_PASSWORD))return wantsJson?json({error:'비밀번호를 확인해 주세요.'},401):redirect('/admin?login=failed');
      const value=(Date.now()+8*3600*1000)+'.'+crypto.randomUUID().replaceAll('-','');
      const signed=cookie(value+'.'+await sign(env,value),28800);
      return wantsJson?Response.json({ok:true},{headers:{...headers,'Set-Cookie':signed}}):redirect('/admin',signed);
    }
    const authed=await logged(req,env);
    if(!authed){
      if(p.startsWith(apiPrefix))return json({error:'관리자 로그인이 필요합니다.'},401);
      if(p!=='/admin'||m!=='GET')return redirect('/admin');
      const r=await asset(req,env,'/_studio/login.html',true);
      const text=(await r.text()).replace('__MESSAGE__',u.searchParams.has('login')?'비밀번호를 확인해 주세요.':'');
      const h=new Headers(r.headers);h.delete('Content-Length');h.delete('ETag');
      return new Response(text,{status:r.status,headers:h});
    }
    if(p==='/admin/logout'&&m==='POST')return redirect('/admin',cookie('',0));
    if(p==='/admin'&&m==='GET')return asset(req,env,'/_studio/worker-admin.html',true);
    if(p==='/admin/cards'&&m==='GET')return asset(req,env,'/_studio/index.html',true);
    if(p.startsWith(apiPrefix))return await endpoint(req,env,p);
    return new Response('Not found',{status:404});
  }catch(e){
    if(e instanceof SyntaxError||e instanceof TypeError||['카드 편집 데이터','파일 또는 입력','입력 내용'].some(s=>e.message.startsWith(s)))return json({error:'입력 데이터나 파일을 확인해 주세요.'},400);
    console.error('Admin operation failed',e.message);
    return json({error:'저장 서비스에 연결하지 못했습니다.'},503);
  }
}};

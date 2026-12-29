'use strict';
document.querySelector('form').addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.currentTarget,status=document.querySelector('[role=status]'),button=form.querySelector('button');
  button.disabled=true;
  try{
    const r=await fetch(form.action,{method:'POST',mode:'same-origin',headers:{Accept:'application/json'},body:new URLSearchParams(new FormData(form))});
    const data=await r.json().catch(()=>({}));
    if(!r.ok||!data.ok)throw Error(data.error||'로그인하지 못했습니다. 다시 시도해 주세요.');
    location.assign('/admin');
  }catch(err){status.textContent=err.message;button.disabled=false;}
});

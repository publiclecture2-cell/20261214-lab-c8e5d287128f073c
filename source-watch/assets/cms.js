'use strict';
const form = document.getElementById('cms');
const statusBox = document.getElementById('cms-status');
const fileData = file => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.split(',')[1]);
  reader.onerror = () => reject(new Error('사진 파일을 읽을 수 없습니다.'));
  reader.readAsDataURL(file);
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  const fields = new FormData(form);
  const payload = Object.fromEntries(['title','body','tags','url','alt'].map(key => [key, fields.get(key)]));
  payload.categories = fields.getAll('category');
  const file = fields.get('photo');
  if (!payload.categories.length) { statusBox.textContent = '기사 분류를 하나 이상 선택해 주세요.'; return; }
  if (file.size > 5*1024*1024 || (file.size && !payload.alt.trim())) {
    statusBox.textContent = '사진은 5MB 이하여야 하며 사진 설명이 필요합니다.'; return;
  }
  const button = form.querySelector('button');
  button.disabled = true;
  statusBox.textContent = '기사를 등록하는 중입니다.';
  try {
    if (file.size) payload.photo = await fileData(file);
    const response = await fetch('/admin', {
      method:'POST', mode:'same-origin',
      headers:{'Content-Type':'application/json','X-Admin-Token':form.dataset.token},
      body:JSON.stringify(payload)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.id) throw new Error(data.error || '등록하지 못했습니다. 화면을 다시 열고 시도해 주세요.');
    const link = document.createElement('a');
    link.href = '/article/' + data.id;
    link.textContent = '등록한 기사 보기';
    statusBox.replaceChildren('기사를 등록했습니다. ', link);
    const li=document.createElement('li');
    const recent=link.cloneNode();
    recent.textContent=payload.title;
    li.append(recent);
    const list=form.parentElement.querySelector('ul');
    if (list.firstElementChild && !list.firstElementChild.querySelector('a')) list.replaceChildren();
    list.prepend(li);
    form.reset();
  } catch (error) { statusBox.textContent = error.message; }
  finally { button.disabled = false; }
});

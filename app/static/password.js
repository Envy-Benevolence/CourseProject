'use strict';
(() => {
  const dialog = document.createElement('dialog');
  dialog.className = 'atlas-dialog password-dialog';
  dialog.id = 'password-dialog';
  dialog.setAttribute('aria-labelledby', 'password-title');
  document.body.append(dialog);
  let busy = false;
  dialog.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
  dialog.addEventListener('close', () => { dialog.replaceChildren(); });
  function openPassword() {
    if (!user || !token || dialog.open) return;
    const accountId = user.id;
    dialog.innerHTML = `<div class="atlas-modal-head"><div><div class="atlas-kicker">LIBRA ATLAS / БЕЗОПАСНОСТЬ</div><h2 id="password-title">Смена пароля</h2></div><button class="atlas-close" type="button" aria-label="Закрыть">×</button></div>
      <form class="password-form">
      <input type="text" name="username" autocomplete="username" hidden>
      <label>Старый пароль<input name="old_password" type="password" autocomplete="current-password" required autofocus></label>
      <label>Новый пароль<input name="new_password" type="password" autocomplete="new-password" minlength="8" maxlength="72" required></label>
      <label>Повторите новый пароль<input name="confirm_password" type="password" autocomplete="new-password" minlength="8" maxlength="72" required></label>
      <label class="password-reveal"><input type="checkbox"> Показать пароли</label>
      <p class="muted">Не менее 8 символов, не более 72 байт UTF-8. Другие сеансы этого аккаунта будут завершены.</p>
      <p class="password-error" role="alert" hidden></p>
      <button class="button atlas-gold" type="submit">Сохранить пароль</button>
      </form>`;
    const form=dialog.querySelector('form'), submit=form.querySelector('[type=submit]'), close=dialog.querySelector('.atlas-close'), error=form.querySelector('.password-error');
    form.elements.username.value=user.username;
    close.onclick=()=>{ if(!busy) dialog.close(); };
    form.querySelector('[type=checkbox]').onchange=e=>{ for(const k of ['old_password','new_password','confirm_password']) form.elements[k].type=e.target.checked?'text':'password'; };
    function fail(text){error.hidden=false;error.textContent=text;}
    form.onsubmit=async e=>{
      e.preventDefault();if(busy)return;
      error.hidden=true;
      const body=Object.fromEntries(['old_password','new_password','confirm_password'].map(k=>[k,form.elements[k].value]));
      if(body.new_password!==body.confirm_password){fail('Новые пароли не совпадают');return;}
      if(new TextEncoder().encode(body.new_password).length>72){fail('Пароль превышает 72 байта UTF-8');return;}
      busy=true;submit.disabled=true;close.disabled=true;submit.textContent='Сохранение…';
      try{
        const result=await api('/auth/change-password',{method:'POST',body});
        if(user?.id===accountId){token=result.access_token;sessionStorage.setItem('library_token',token);}
        dialog.close();toast('Пароль успешно изменён');
      }catch(err){fail(err.message||'Не удалось изменить пароль');}
      finally{busy=false;submit.disabled=false;close.disabled=false;submit.textContent='Сохранить пароль';}
    };
    dialog.showModal();
  }
  function addButton(){
    if(location.pathname!=='/profile')return;
    const head=main.querySelector('.sectionhead');if(!head)return;
    const existing=head.querySelector('[data-change-password]');
    if(!user||!token){existing?.remove();return;}
    if(existing)return;
    const button=document.createElement('button');button.className='button secondary';button.type='button';button.dataset.changePassword='';button.textContent='Сменить пароль';button.onclick=openPassword;
    const link=head.querySelector('a[href="/catalog"]');if(!link)return;
    let group=head.querySelector('.password-profile-actions');
    if(!group){group=document.createElement('div');group.className='password-profile-actions';link.before(group);group.append(link);}
    group.prepend(button);
  }
  // Profile rendering is asynchronous; reinsert the control only on actual changes.
  new MutationObserver(addButton).observe(main,{childList:true,subtree:true});
  new MutationObserver(addButton).observe(document.querySelector('#account'),{childList:true});
  addButton();
})();

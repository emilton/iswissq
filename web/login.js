'use strict';
document.querySelector('#login-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button=event.currentTarget.querySelector('button'),error=document.querySelector('#login-error');
  button.disabled=true;error.hidden=true;
  try {
    const response=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:document.querySelector('#site-password').value})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.detail||'Sign-in failed. Try again.');
    location.replace(data.next);
  }catch(failure){error.textContent=failure.message;error.hidden=false;}
  finally{button.disabled=false;}
});

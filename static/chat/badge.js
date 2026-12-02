(() => {
    const badge=document.querySelector('[data-unread-count]');
    if(!badge || badge.dataset.started || document.body.dataset.syncUrl || document.querySelector('[data-chat]')) return;
    badge.dataset.started='true';
    let timer,busy=false,failures=0,retry=0;
    const interval=Number(badge.dataset.interval || 4)*1000;
    const schedule=()=>{clearTimeout(timer);if(!document.hidden)timer=setTimeout(poll,Math.max(retry,Math.min(120000,interval*2**failures)));};
    async function poll(){
        if(busy || document.hidden)return;busy=true;
        const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);
        try{const response=await fetch(badge.dataset.url,{credentials:'same-origin',cache:'no-store',signal:controller.signal});if(response.status===429){retry=Math.max(interval*2,Number(response.headers.get('Retry-After')||3)*1000);}if(!response.ok)throw new Error();const data=await response.json();badge.textContent=((data.unread || 0) + (data.trade_unread || 0)) || '';failures=0;retry=0;}
        catch(_){failures=Math.min(3,failures+1);}finally{clearTimeout(timeout);busy=false;schedule();}
    }
    document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden)poll();});
    window.addEventListener('online',()=>{failures=0;poll();});schedule();
})();

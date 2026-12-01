(() => {
    'use strict';
    const root = document.querySelector('[data-chat]');
    if (!root || root.dataset.started) return;
    root.dataset.started = 'true';
    const log = root.querySelector('[data-chat-log]'), form = root.querySelector('form');
    const input = form.elements.content, submit = form.querySelector('button'), feedback = root.querySelector('[data-chat-feedback]');
    let cursor = Number(root.dataset.cursor), timer, running = false, sending = false, reading = false, failures = 0, retry = 0, readThrough = 0, catchingUp = false, outgoingContent = null;
    const interval = Number(root.dataset.interval) * 1000;
    const history = root.dataset.history === 'true';
    const token = () => form.elements.csrfmiddlewaretoken.value;
    const uuid = () => crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c => { const r = crypto.getRandomValues(new Uint8Array(1))[0]%16; return (c==='x'?r:(r&3|8)).toString(16); });
    const ids = new Set([...log.querySelectorAll('[data-message-id]')].map(node => Number(node.dataset.messageId)));
    const nearBottom = () => log.scrollHeight-log.scrollTop-log.clientHeight < 80;
    function add(message) {
        if (ids.has(message.id)) return;
        const follow = nearBottom();
        log.querySelector('[data-chat-empty]')?.remove();
        const row = document.createElement('article'); row.dataset.messageId = message.id;
        row.className = 'chat-message' + (message.mine ? ' mine' : '');
        const bubble = document.createElement('div'); bubble.className='chat-bubble';
        const content = document.createElement('p'); content.textContent=message.content;
        const time = document.createElement('time'); time.textContent=new Date(message.time).toLocaleString('zh-CN');
        bubble.append(content,time); row.append(bubble);
        const next=[...log.querySelectorAll('[data-message-id]')].find(node=>Number(node.dataset.messageId)>message.id);
        log.insertBefore(row,next || null); ids.add(message.id);
        if (follow || message.mine) log.scrollTop=log.scrollHeight;
    }
    async function request(url, options={}) {
        const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),10000);
        try {
            const response=await fetch(url,{credentials:'same-origin',cache:'no-store',signal:controller.signal,...options});
            if (response.status===429) { retry=Math.max(interval*2,Number(response.headers.get('Retry-After')||3)*1000); throw new Error('操作较频繁，稍后重试，输入已保留。'); }
            const data=await response.json(); if(!response.ok) throw new Error(data.error || '暂时无法连接，输入已保留。'); return data;
        } finally { clearTimeout(timeout); }
    }
    async function markRead() {
        if(reading || history || document.hidden || !nearBottom() || cursor<=readThrough) return;
        reading=true;
        const through=cursor;
        try {
            const data=await request(root.dataset.read,{method:'POST',headers:{'X-CSRFToken':token(),'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({through})});
            readThrough=through; document.querySelectorAll('[data-unread-count]').forEach(node=>node.textContent=data.unread || '');
        } finally {reading=false;}
    }
    const schedule=()=>{ clearTimeout(timer); if(!document.hidden && !history) timer=setTimeout(poll,catchingUp && !failures ? 1000 : Math.max(retry,Math.min(120000,interval*2**failures))); };
    async function poll() {
        if(running || document.hidden || history) return; running=true;
        try {
            const data=await request(root.dataset.updates+'?after='+cursor);
            data.messages.forEach(message=>{add(message);cursor=Math.max(cursor,message.id);});
            const price=root.querySelector('[data-chat-price]'), status=root.querySelector('[data-chat-status]');
            if(price.textContent!=='¥'+data.product.price) price.textContent='¥'+data.product.price;
            if(status.textContent!==data.product.status) status.textContent=data.product.status;
            document.querySelectorAll('[data-unread-count]').forEach(node=>node.textContent=data.unread || '');
            await markRead(); failures=0;retry=0;feedback.textContent='自动同步 · 纯文字交流';
            catchingUp = data.more;
        } catch(error) { failures=Math.min(3,failures+1);feedback.textContent=error.message; }
        finally {running=false; schedule();}
    }
    form.addEventListener('submit',async event=>{
        event.preventDefault(); if(sending) return;
        const value=input.value.trim(); if(!value || value.length>1000){feedback.textContent='请输入1至1000字消息。';return;}
        if(outgoingContent!==value){form.elements.client_id.value=uuid();outgoingContent=value;}
        sending=true;submit.disabled=true;
        try {
            const data=await request(form.action,{method:'POST',headers:{'X-CSRFToken':token()},body:new FormData(form)});
            add(data.message); // Do not advance receive cursor: earlier incoming messages must not be skipped.
            if(input.value.trim()===value) input.value=''; form.elements.client_id.value=uuid();outgoingContent=null;feedback.textContent='已发送';
            poll();
        } catch(error){ feedback.textContent=error.message; }
        finally{sending=false;submit.disabled=false;}
    });
    log.scrollTop=log.scrollHeight;
    log.addEventListener('scroll',()=>{if(!running) markRead().catch(()=>{});});
    document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden) poll();});
    window.addEventListener('online',()=>{failures=0;poll();});
    window.addEventListener('offline',()=>{feedback.textContent='网络连接中断，输入已保留。';});
    if(!history){markRead().catch(()=>{});schedule();}
})();

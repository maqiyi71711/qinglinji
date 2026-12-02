(() => {
    'use strict';
    const root = document.querySelector('[data-chat]');
    if (!root || root.dataset.started) return;
    root.dataset.started = 'true';
    const log = root.querySelector('[data-chat-log]'), form = root.querySelector('form');
    const reviews = root.querySelector('[data-chat-reviews]');
    const input = form.elements.content, submit = form.querySelector('button[type="submit"]'), feedback = root.querySelector('[data-chat-feedback]');
    const fileInput=form.elements.image, selection=root.querySelector('[data-chat-selection]'), preview=root.querySelector('[data-chat-preview]');
    const cancelImage=root.querySelector('[data-chat-cancel]'), lightbox=root.querySelector('[data-chat-lightbox]');
    let selectedFile=null, previewUrl=null, outgoingFile=null;
    let cursor = Number(root.dataset.cursor), timer, running = false, sending = false, reading = false, failures = 0, retry = 0, readThrough = 0, catchingUp = false, outgoingContent = null;
    const interval = Number(root.dataset.interval) * 1000;
    const history = root.dataset.history === 'true';
    const token = () => form.elements.csrfmiddlewaretoken.value;
    const uuid = () => crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c => { const r = crypto.getRandomValues(new Uint8Array(1))[0]%16; return (c==='x'?r:(r&3|8)).toString(16); });
    const ids = new Set([...log.querySelectorAll('[data-message-id]')].map(node => Number(node.dataset.messageId)));
    const nearBottom = () => log.scrollHeight-log.scrollTop-log.clientHeight < 80;
    function attachImage(button) {
        const picture=button.querySelector('img');
        if(button.dataset.bound) return; button.dataset.bound='true';
        picture.addEventListener('error',()=>{button.nextElementSibling.hidden=false;});
        button.addEventListener('click',()=>{
            const large=root.querySelector('[data-chat-large]'),error=root.querySelector('[data-chat-large-error]');
            error.hidden=true;large.onerror=()=>{error.hidden=false;};large.src=button.dataset.chatFull;
            lightbox.showModal();
        });
    }
    root.querySelectorAll?.('[data-chat-full]').forEach(attachImage);
    root.querySelector('[data-chat-close]')?.addEventListener('click',()=>lightbox.close());
    function clearSelection(){
        if(previewUrl) URL.revokeObjectURL(previewUrl);previewUrl=null;selectedFile=null;
        if(fileInput)fileInput.value='';if(selection)selection.hidden=true;
    }
    if(fileInput){
        fileInput.addEventListener('change',()=>{
            const file=fileInput.files[0];clearSelection();
            if(!file)return;
            if(!/\.(jpe?g|png|webp)$/i.test(file.name)||file.size>5*1024*1024){feedback.textContent='请选择5MB以内的JPEG、PNG或WebP图片。';return;}
            selectedFile=file;previewUrl=URL.createObjectURL(file);preview.src=previewUrl;selection.hidden=false;
            feedback.textContent='图片已选择，点击发送后才会上传。';
        });
        cancelImage.addEventListener('click',clearSelection);
    }
    function add(message) {
        if (ids.has(message.id)) return;
        const follow = nearBottom();
        log.querySelector('[data-chat-empty]')?.remove();
        const row = document.createElement('article'); row.dataset.messageId = message.id;
        row.className = 'chat-message' + (message.kind==='PRICE_CHANGE'?' system':message.mine ? ' mine' : '');
        const bubble = document.createElement('div'); bubble.className='chat-bubble';
        const content = document.createElement('p'); content.textContent=message.content;
        if(message.kind==='PRICE_CHANGE'){
            content.className='system-label';content.textContent='系统通知 · 商品价格已更新';
            const title=document.createElement('h3');title.textContent=message.title;
            const prices=document.createElement('p'),old=document.createElement('del'),fresh=document.createElement('strong');
            old.textContent='原价 ¥'+message.old_price;fresh.textContent='现价 ¥'+message.new_price;fresh.className='price';prices.append(old,' → ',fresh);
            const hint=document.createElement('p');hint.textContent=Number(message.new_price)<Number(message.old_price)?'商品已降价，请以最新价格为准。':'商品价格上涨，请以最新价格为准。';
            const link=document.createElement('a');link.href=message.product_url;link.textContent='查看商品';
            bubble.append(content,title,prices,hint,link);
        }else if(message.kind==='IMAGE'){
            const button=document.createElement('button');button.type='button';button.className='chat-image-button';button.dataset.chatFull=message.image;button.setAttribute('aria-label','查看聊天大图');
            const img=document.createElement('img');img.className='chat-picture';img.alt='聊天图片';img.loading='lazy';img.decoding='async';img.src=message.thumbnail;button.append(img);
            const error=document.createElement('p');error.className='image-load-error';error.hidden=true;error.textContent='图片暂时无法加载，请重新打开会话后重试。';
            bubble.append(button,error,content);attachImage(button);
        }else bubble.append(content);
        const time = document.createElement('time'); time.textContent=new Date(message.time).toLocaleString('zh-CN');
        bubble.append(time); row.append(bubble);
        const next=[...log.querySelectorAll('[data-message-id]')].find(node=>Number(node.dataset.messageId)>message.id);
        log.insertBefore(row,next || null); ids.add(message.id);
        if (follow || message.mine) log.scrollTop=log.scrollHeight;
    }
    async function request(url, options={}) {
        const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),10000);
        try {
            const response=await fetch(url,{credentials:'same-origin',cache:'no-store',signal:controller.signal,...options});
            if (response.status===429) { retry=Math.max(interval*2,Number(response.headers.get('Retry-After')||3)*1000); throw new Error('操作较频繁，稍后重试，输入已保留。'); }
            const data=await response.json(); if(!response.ok) throw new Error(data.error || '暂时无法连接，输入和选图已保留。'); return data;
        } finally { clearTimeout(timeout); }
    }
    async function markRead() {
        if(reading || history || document.hidden || !nearBottom() || cursor<=readThrough) return;
        reading=true;
        const through=cursor;
        try {
            const data=await request(root.dataset.read,{method:'POST',headers:{'X-CSRFToken':token(),'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({through})});
            readThrough=through;
        } finally {reading=false;}
    }
    const schedule=()=>{ clearTimeout(timer); if(!document.hidden && !history) timer=setTimeout(poll,catchingUp && !failures ? 1000 : Math.max(retry,Math.min(120000,interval*2**failures))); };
    async function poll() {
        if(running || document.hidden || history) return; running=true;
        try {
            const params = new URLSearchParams({after: cursor, reviews: reviews.dataset.chatReviews});
            const data=await request(root.dataset.updates+'?'+params);
            data.messages.forEach(message=>{add(message);cursor=Math.max(cursor,message.id);});
            if (data.reviews && data.reviews.version !== reviews.dataset.chatReviews) {
                // The fragment uses the same autoescaped Django template as the first page.
                reviews.innerHTML = data.reviews.html;
                reviews.hidden = !data.reviews.html;
                reviews.dataset.chatReviews = data.reviews.version;
            }
            const price=root.querySelector('[data-chat-price]'), status=root.querySelector('[data-chat-status]');
            if(price.textContent!=='¥'+data.product.price) price.textContent='¥'+data.product.price;
            if(status.textContent!==data.product.status) status.textContent=data.product.status;
            document.querySelectorAll('[data-unread-count]').forEach(node=>node.textContent=((data.unread || 0) + (data.trade_unread || 0)) || '');
            await markRead(); failures=0;retry=0;if(!sending)feedback.textContent='自动同步 · 支持文字和图片';
            catchingUp = data.more;
        } catch(error) { failures=Math.min(3,failures+1);feedback.textContent=error.message; }
        finally {running=false; schedule();}
    }
    form.addEventListener('submit',async event=>{
        event.preventDefault(); if(sending) return;
        const value=input.value.trim(), file=selectedFile;
        if((!value&&!file)||value.length>1000){feedback.textContent='请输入最多1000字文字或选择一张图片。';return;}
        const fingerprint=value+'|'+(file?file.name+':'+file.size+':'+file.lastModified:'');
        if(outgoingContent!==fingerprint || outgoingFile!==file){form.elements.client_id.value=uuid();outgoingContent=fingerprint;outgoingFile=file;}
        sending=true;submit.disabled=true;
        feedback.textContent=file?'图片上传中，请稍候…':'正在发送…';
        try {
            const body=new FormData(form);if(fileInput){body.delete('image');if(file)body.append('image',file,file.name);}
            const data=await request(form.action,{method:'POST',headers:{'X-CSRFToken':token()},body});
            add(data.message); // Do not advance receive cursor: earlier incoming messages must not be skipped.
            if(input.value.trim()===value) input.value='';if(selectedFile===file)clearSelection();form.elements.client_id.value=uuid();outgoingContent=null;outgoingFile=null;feedback.textContent='已发送';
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

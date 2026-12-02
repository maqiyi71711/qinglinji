(() => {
    'use strict';
    if (window.qinglinjiSyncStarted) return;
    const url = document.body.dataset.syncUrl;
    if (!url) return;
    window.qinglinjiSyncStarted = true;
    let revision = '', timer, running = false, failures = 0;
    const interval = Math.max(3000, Number(document.body.dataset.syncInterval || 4) * 1000);
    let retryAfter = 0;
    const indicator = document.createElement('p');
    indicator.className = 'product-meta';
    indicator.setAttribute('role', 'status');
    indicator.textContent = '自动同步';
    document.querySelector('main').append(indicator);
    const schedule = () => {
        clearTimeout(timer);
        if (!document.hidden) timer = setTimeout(poll, Math.max(retryAfter, Math.min(120000, interval * 2 ** failures)));
    };
    async function poll() {
        if (running || document.hidden) return;
        running = true;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 10000);
        try {
            const endpoint = new URL(url, location.origin);
            endpoint.search = location.search;
            if (revision) endpoint.searchParams.set('revision', revision);
            const response = await fetch(endpoint, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal});
            if (response.status === 404 && document.body.dataset.syncKind === 'product') {
                const region = document.querySelector('[data-sync-region]');
                if (region) region.textContent = '商品已下架或不可见，请返回商品列表。';
                indicator.textContent = '商品当前不可见';
                return;
            }
            if (response.status === 429) {
                const header = response.headers.get('Retry-After');
                const seconds = Number(header);
                retryAfter = Math.min(300000, Math.max(interval * 2, Number.isFinite(seconds) && header ? seconds * 1000 : Date.parse(header) - Date.now() || 0));
                throw new Error('rate limit');
            }
            if (!response.ok) throw new Error('network');
            const data = await response.json();
            document.querySelectorAll('[data-unread-count]').forEach(node => {node.textContent = ((data.unread || 0) + (data.trade_unread || 0)) || '';});
            if (data.changed) {
                const fresh = new DOMParser().parseFromString(data.html, 'text/html');
                const oldRegions = [...document.querySelectorAll('[data-sync-region]')];
                const newRegions = [...fresh.querySelectorAll('[data-sync-region]')];
                if (oldRegions.length !== newRegions.length) throw new Error('layout');
                if (oldRegions.some(region => region.contains(document.activeElement))) {
                    indicator.textContent = '有更新，操作结束后同步';
                } else {
                    const scroll = {x: window.scrollX, y: window.scrollY};
                    oldRegions.forEach((region, i) => region.replaceWith(newRegions[i]));
                    window.scrollTo(scroll.x, scroll.y);
                    revision = data.revision;
                    indicator.textContent = '自动同步';
                }
            } else indicator.textContent = '自动同步';
            failures = 0;
            retryAfter = 0;
        } catch (_) {
            failures = Math.min(failures + 1, 3);
            indicator.textContent = '连接暂时中断，正在重新连接…';
        } finally {
            clearTimeout(timeout);
            running = false;
            schedule();
        }
    }
    document.addEventListener('visibilitychange', () => {
        clearTimeout(timer);
        if (!document.hidden) poll();
    });
    window.addEventListener('online', () => { failures = 0; poll(); });
    window.addEventListener('offline', () => { indicator.textContent = '网络连接中断'; });
    schedule();
})();

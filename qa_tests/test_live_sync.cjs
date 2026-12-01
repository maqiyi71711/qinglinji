// Dependency-free behavior checks for the polling controller, outside a browser.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/sync/live.js'), 'utf8');

function fixture(interval = 10) {
    const timers = new Map(), events = {}, indicator = {};
    let sequence = 0, requests = 0, response;
    const document = {
        body: {dataset: {syncUrl: '/sync/products/', syncKind: 'products', syncInterval: String(interval)}},
        hidden: false, activeElement: null,
        createElement: () => ({setAttribute() {}, ...indicator}),
        querySelector: () => ({append() {}}), querySelectorAll: () => [],
        addEventListener: (name, fn) => { events[name] = fn; },
    };
    const context = {
        document, window: {addEventListener: (name, fn) => { events[name] = fn; }},
        location: {origin: 'https://fixture.example', search: '?q=book&page=2'},
        URL, AbortController, Date, Number, Math,
        setTimeout: (fn, ms) => { timers.set(++sequence, {fn, ms}); return sequence; },
        clearTimeout: id => timers.delete(id),
        fetch: async url => { requests++; assert.equal(url.searchParams.get('q'), 'book'); return response; },
    };
    vm.runInNewContext(source, context);
    return {timers, events, document, context, get requests() { return requests; },
            respond(value) { response = value; },
            async tick() { const [id,timer] = [...timers][0]; timers.delete(id); await timer.fn(); }};
}

(async () => {
    const f = fixture();
    assert.equal([...f.timers.values()][0].ms, 10000);
    f.respond({ok: true, status: 200, json: async () => ({changed: false, revision: 'same'})});
    await f.tick();
    assert.equal(f.requests, 1);
    assert.equal([...f.timers.values()][0].ms, 10000);
    vm.runInNewContext(source, f.context);
    assert.equal(f.timers.size, 1, 'duplicate script must not create another timer');
    f.document.hidden = true; f.events.visibilitychange();
    assert.equal(f.timers.size, 0, 'hidden page pauses');
    f.document.hidden = false;
    f.respond({ok: false, status: 429, headers: {get: () => '45'}});
    f.events.visibilitychange();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(f.requests, 2);
    assert.equal([...f.timers.values()][0].ms, 45000, 'honor Retry-After');
    let finish;
    f.respond({ok: true, status: 200, json: () => new Promise(resolve => { finish = resolve; })});
    const inFlight = f.tick();
    await new Promise(resolve => setImmediate(resolve));
    f.events.online();
    assert.equal(f.requests, 3, 'online event must not overlap existing request');
    finish({changed: false}); await inFlight;
    assert.equal([...f.timers.values()][0].ms, 10000, 'successful retry resets backoff');
    const lan = fixture(4);
    assert.equal([...lan.timers.values()][0].ms, 4000);
    console.log('PASS: public 10s, LAN 4s, unchanged, single timer, hidden pause, immediate resume, HTTP 429 backoff, no overlap, recovery');
})().catch(error => { console.error(error); process.exitCode = 1; });

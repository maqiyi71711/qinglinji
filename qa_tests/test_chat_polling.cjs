// Behavior checks for request scheduling and failed-send recovery; no browser dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const chatSource = fs.readFileSync(path.join(__dirname, '../static/chat/chat.js'), 'utf8');
const badgeSource = fs.readFileSync(path.join(__dirname, '../static/chat/badge.js'), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

function fixture(interval = 10, badgeOnly = false, withImage = false) {
    const timers = new Map(), events = {}, nodes = [], requests = [], replies = [];
    let sequence = 0, nonce = 0;
    const badge = {dataset: {interval, url: '/chat/badge/'}, textContent: ''};
    const feedback = {}, price = {textContent: '¥59.00'}, status = {textContent: '在售'};
    let reviewRenders = 0;
    const reviews = {dataset: {chatReviews: 'empty'}, hidden: true,
        set innerHTML(value) {this.html = value; reviewRenders++;}};
    const input = {value: ''}, submit = {};
    const fileInput={files:[],value:'',addEventListener(name,fn){events.fileChange=fn;}}, selection={hidden:true}, preview={},cancel={addEventListener(name,fn){events.cancelImage=fn;}};
    const form = {elements: {content: input, client_id: {value: ''}, csrfmiddlewaretoken: {value: 'csrf'}},
        action: '/chat/1/send/', querySelector: () => submit,
        addEventListener: (name, fn) => { events.submit = fn; }};
    const log = {scrollHeight: 100, scrollTop: 0, clientHeight: 100,
        querySelector: () => null, querySelectorAll: () => nodes,
        insertBefore: (node, next) => { const i = nodes.indexOf(next); nodes.splice(i < 0 ? nodes.length : i, 0, node); },
        addEventListener: () => {}};
    if(withImage)form.elements.image=fileInput;
    const root = {dataset: {cursor: '0', interval, updates: '/chat/1/updates/', read: '/chat/1/read/'},
        querySelector: selector => ({'[data-chat-log]': log, form, '[data-chat-feedback]': feedback, '[data-chat-reviews]': reviews,
            '[data-chat-price]': price, '[data-chat-status]': status,'[data-chat-selection]':selection,
            '[data-chat-preview]':preview,'[data-chat-cancel]':cancel})[selector]};
    const document = {hidden: false, body: {dataset: {}},
        querySelector: selector => selector === '[data-chat]' ? (badgeOnly ? null : root) : badge,
        querySelectorAll: () => [badge],
        createElement: () => ({dataset: {}, append() {}}),
        addEventListener: (name, fn) => { events[name] = fn; }};
    const context = {document, window: {addEventListener: (name, fn) => { events[name] = fn; }},
        crypto: {randomUUID: () => `nonce-${++nonce}`}, URL:{createObjectURL:()=> 'blob:preview',revokeObjectURL(){}},URLSearchParams, AbortController, Uint8Array,
        FormData: class {constructor() {this.content = input.value; this.client_id = form.elements.client_id.value;} delete(key){delete this[key];} append(key,value){this[key]=value;}},
        setTimeout: (fn, ms) => {timers.set(++sequence, {fn, ms}); return sequence;},
        clearTimeout: id => timers.delete(id),
        fetch: async (url, options) => {
            requests.push({url, options});
            const reply = replies.shift();
            if (reply instanceof Error) throw reply;
            return typeof reply === 'function' ? reply() : reply;
        }};
    const source = badgeOnly ? badgeSource : chatSource;
    vm.runInNewContext(source, context);
    return {context, source, timers, events, document, root, badge, feedback, input, form, nodes, requests,fileInput,selection,reviews,
        reviewRenders() {return reviewRenders;},
        reply(data, status = 200, retry = '45') {replies.push({ok: status === 200, status,
            headers: {get: () => retry}, json: async () => data});},
        queue(reply) {replies.push(reply);},
        delay() {return [...timers.values()][0]?.ms;},
        async tick() {const [id, timer] = [...timers][0]; timers.delete(id); await timer.fn();},
        async send() {await events.submit({preventDefault() {}});}};
}

(async () => {
    const f = fixture();
    assert.equal(f.delay(), 10000);
    vm.runInNewContext(f.source, f.context);
    assert.equal(f.timers.size, 1, 'duplicate chat script creates no timer');
    f.document.hidden = true; f.events.visibilitychange();
    assert.equal(f.timers.size, 0);
    f.reply({}, 429); f.document.hidden = false; f.events.visibilitychange(); await flush();
    assert.equal(f.delay(), 45000, 'chat honors Retry-After');
    f.reply({messages: [], more: false, unread: 0, product: {price: '49.00', status: '在售'}});
    await f.tick(); assert.equal(f.delay(), 10000);
    let finish;
    f.queue(() => new Promise(resolve => {finish = resolve;}));
    const pending = f.tick(); await flush();
    const before = f.requests.length;
    f.events.online(); await flush();
    assert.equal(f.requests.length, before, 'no overlapping poll');
    finish({ok: true, json: async () => ({messages: [], more: false, unread: 0, product: {price: '49.00', status: '在售'}})});
    await pending;
    f.input.value = '请保留草稿';
    f.queue(new Error('offline')); await f.send();
    assert.equal(f.input.value, '请保留草稿');
    const firstNonce = f.requests.at(-1).options.body.client_id;
    f.reply({}, 429); await f.send();
    assert.equal(f.requests.at(-1).options.body.client_id, firstNonce, 'retry keeps idempotency key');
    f.input.value = '修改后的草稿'; f.queue(new Error('offline')); await f.send();
    assert.notEqual(f.requests.at(-1).options.body.client_id, firstNonce);
    const badge = fixture(10, true);
    vm.runInNewContext(badge.source, badge.context);
    assert.equal(badge.timers.size, 1, 'duplicate badge script creates no timer');
    badge.reply({}, 429); await badge.tick(); assert.equal(badge.delay(), 45000);
    badge.queue(new Error('offline')); await badge.tick(); assert.ok(badge.delay() >= 40000);
    badge.reply({unread: 2}); await badge.tick();
    assert.equal(badge.badge.textContent, 2); assert.equal(badge.delay(), 10000);
    assert.equal(fixture(4).delay(), 4000);
    const image = fixture(10,false,true);
    const file={name:'photo.png',size:1200,lastModified:1};image.fileInput.files=[file];image.events.fileChange();
    assert.equal(image.requests.length,0,'choosing image must not send');assert.equal(image.selection.hidden,false);
    image.input.value='image caption';image.queue(new Error('offline'));await image.send();
    const imageNonce=image.requests.at(-1).options.body.client_id;
    assert.equal(image.selection.hidden,false);assert.equal(image.input.value,'image caption');
    image.reply({},429);await image.send();assert.equal(image.requests.at(-1).options.body.client_id,imageNonce);
    image.fileInput.files=[{...file}];image.events.fileChange();image.queue(new Error('offline'));await image.send();
    assert.notEqual(image.requests.at(-1).options.body.client_id,imageNonce,'different selection uses a new nonce');
    image.events.cancelImage();assert.equal(image.selection.hidden,true);assert.equal(image.input.value,'image caption');
    const reviewChat = fixture(4);
    reviewChat.input.value = '互评更新时保留聊天草稿';
    const update = {messages: [], more: false, product: {price: '49.00', status: '已售出'},
        reviews: {version: 'published', html: '<article data-review-order="1">已互评</article>'}};
    reviewChat.reply(update); await reviewChat.tick();
    assert.match(reviewChat.requests.at(-1).url, /reviews=empty/);
    assert.equal(reviewChat.reviews.hidden, false);
    assert.equal(reviewChat.reviews.html, update.reviews.html);
    reviewChat.reply(update); await reviewChat.tick();
    assert.match(reviewChat.requests.at(-1).url, /after=0&reviews=published/);
    assert.equal(reviewChat.reviewRenders(), 1, 'the same review snapshot does not render twice');
    assert.equal(reviewChat.input.value, '互评更新时保留聊天草稿');
    reviewChat.reply({...update, reviews: {version: 'moderated', html: ''}}); await reviewChat.tick();
    assert.equal(reviewChat.reviews.hidden, true);
    assert.equal(reviewChat.reviews.html, '');
    console.log('PASS: review snapshots publish once, preserve the draft and cursor, and reflect moderation');
    console.log('PASS: chat/badge 10s/4s, duplicate guard, hidden/resume, no overlap, 429/network backoff, recovery, draft and retry nonce');
})().catch(error => {console.error(error); process.exitCode = 1;});

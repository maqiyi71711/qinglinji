const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname,'../static/market/image-preview.js'),'utf8');
const events = {}, revoked = [];
let listeners = 0, sequence = 0;
function node(name) {return {hidden:true,dataset:{},
    addEventListener(type,fn){events[name+':'+type]=fn;listeners++;},
    removeAttribute(key){delete this[key];},focus(){}};}
const input=node('input'),preview=node('preview'),current=node('current'),remove=node('remove'),error=node('error');
input.dataset={maxBytes:'5242880',maxPixels:'20000000'};input.files=[];
const zone={...node('zone'),classList:{add(){},remove(){}}},clear={...node('clear'),checked:true};
const nodes={'[data-image-input]':input,'[data-image-dropzone]':zone,'[data-image-preview]':preview,
    '[data-current-image]':current,'[data-image-remove]':remove,'[data-image-error]':error,'.image-clear input':clear};
const context={document:{querySelector:selector=>nodes[selector]},URL:{createObjectURL:()=>`blob:${++sequence}`,revokeObjectURL:url=>revoked.push(url)}};
vm.runInNewContext(source,context);
const first=listeners;vm.runInNewContext(source,context);
assert.equal(listeners,first,'repeat script must not add listeners');
input.files=[{name:'photo.png',size:2000}];events['input:change']();
assert.equal(clear.checked,false);preview.naturalWidth=880;preview.naturalHeight=660;events['preview:load']();
assert.equal(preview.hidden,false);assert.equal(current.hidden,true);
input.files=[{name:'second.jpg',size:3000}];events['input:change']();assert.deepEqual(revoked,['blob:1']);
input.files=[{name:'bad.svg',size:12}];events['input:change']();
assert.equal(input.value,'');assert.equal(preview.hidden,true);assert.ok(error.textContent);
input.files=[{name:'large.png',size:6000000}];events['input:change']();assert.equal(preview.hidden,true);
input.files=[{name:'pixels.png',size:200}];events['input:change']();preview.naturalWidth=10000;preview.naturalHeight=10000;
events['preview:load']();assert.equal(input.value,'');assert.equal(preview.hidden,true);
events['remove:click']();assert.equal(current.hidden,false);
console.log('PASS: upload preview, duplicate initialization guard, revoke old URL, invalid type/size/pixels rejected, remove restores original');

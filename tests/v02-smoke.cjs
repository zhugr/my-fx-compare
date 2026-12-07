const fs = require('fs');
const assert = require('assert/strict');
const code = fs.readFileSync('app.js','utf8');
// Isolate the pure ranking function with a fixed selected date.
const expr = code.match(/function rankQuotes\(value,mode,rows\)\{[^\n]+\}/)?.[0];
assert.ok(expr, 'rankQuotes exists');
const rank = new Function('date', expr + '; return rankQuotes')(() => '2026-12-07');
const entries = [
 {id:'a',name:'A',rate:'38.5',fee:'0',observed:'2026-12-07'},
 {id:'b',name:'B',rate:'39.5',fee:'0',observed:'2026-12-06'},
 {id:'c',name:'C',rate:'39',fee:'1',observed:'2026-12-07'}
];
let result = rank(1000,'exchange',entries);
assert.equal(result.length,2,'mismatched observed date excluded');
assert.equal(result[0].id,'c');
result = rank(1000,'spending',entries);
assert.equal(result[0].id,'c','lowest spending cost wins');
assert.equal(rank(-100,'exchange',entries).length,0);
assert.equal(rank(100,'exchange',[{...entries[0],observed:''}]).length,0);
assert.ok(fs.readFileSync('index.html','utf8').includes('referenceWarning'));
console.log('V0.2 smoke PASS');

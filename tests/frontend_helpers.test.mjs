import test from "node:test";
import assert from "node:assert/strict";
import {comparison,forecastChart,esc,params,fmt} from "../retailiq/static/lab-helpers.mjs";
test("policy comparison preserves ties and relative adaptive cost",()=>{
 const data={ml:{total_cost:100},adaptive:{total_cost:100},empirical:{total_cost:110},uncertainty:{total_cost:120}};
 const c=comparison(data);assert.equal(c.min,100);assert.equal(c.max,120);
 assert.equal(c.winners.length,2);assert.equal(c.adaptiveDelta,0);
});
test("query parameter encoding",()=>assert.equal(params(9,20,5),"ratio=9&capacity=20&fee=5"));
test("HTML escaping",()=>assert.equal(esc('<script>"&'),"&lt;script&gt;&quot;&amp;"));
test("forecast chart includes interval and observed line",()=>{
 const out=forecastChart([{origin:"2011-10-01",actual:2,q50:3,lower:0,upper:5},{origin:"2011-10-08",actual:4,q50:3,lower:1,upper:6}]);
 assert.match(out,/<polygon/);assert.equal((out.match(/<polyline/g)||[]).length,2);assert.doesNotMatch(out,/NaN/);
});

export const modelLabels={naive:"Last week",rolling_mean:"Four-week mean",seasonal:"Year-ago week",emp_q50:"Historical median",q50:"ML median"};
export const policyNames={last_week:"Last week",rolling_mean:"Four-week mean",empirical:"Historical quantile",ml:"ML quantile",uncertainty:"Uncertainty-only switch",adaptive:"Calibration-informed switch"};
export const fmt=n=>Number(n).toLocaleString("en-GB",{maximumFractionDigits:1});
export const pct=n=>(100*Number(n)).toFixed(1)+"%";
export const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
export async function api(path){const res=await fetch(path);if(!res.ok)throw Error("Request failed ("+res.status+")");return res.json();}
export function params(ratio,capacity,fee){return new URLSearchParams({ratio,capacity,fee}).toString();}
export function comparison(policies){const entries=Object.entries(policies);const min=Math.min(...entries.map(([,p])=>p.total_cost));const max=Math.max(...entries.map(([,p])=>p.total_cost));return {entries,min,max,winners:entries.filter(([,p])=>p.total_cost===min).map(([k])=>policyNames[k]),adaptiveDelta:(policies.adaptive.total_cost/policies.ml.total_cost-1)};}
export function forecastChart(rows){
 const w=820,h=245,left=56,top=15,base=h-37,max=Math.max(1,...rows.map(x=>Math.max(x.actual,x.upper)))*1.05;
 const x=i=>left+i*(w-left-23)/Math.max(1,rows.length-1),y=v=>base-v/max*(base-top);
 const pts=(key,rev=false)=>(rev?[...rows].reverse():rows).map((r,i)=>x(rev?rows.length-1-i:i)+","+y(r[key])).join(" ");
 let out="";
 for(let i=0;i<=4;i++){const v=max*i/4,yy=y(v);out+='<line class="gridline" x1="'+left+'" x2="'+(w-15)+'" y1="'+yy+'" y2="'+yy+'"/><text class="axis" x="'+(left-8)+'" y="'+(yy+4)+'" text-anchor="end">'+esc(fmt(v))+'</text>';}
 out+='<polygon fill="#bce6d9" points="'+pts("upper")+' '+pts("lower",true)+'"/>';
 for(let [key,color] of [["actual","#223f55"],["q50","#188675"]]){
  out+='<polyline points="'+pts(key)+'" fill="none" stroke="'+color+'" stroke-width="2.6"/>';
  rows.forEach((r,i)=>out+='<circle cx="'+x(i)+'" cy="'+y(r[key])+'" r="3.4" fill="'+color+'"><title>'+esc(r.origin+" · "+fmt(r[key]))+'</title></circle>');
 }
 rows.forEach((r,i)=>out+='<text class="axis" text-anchor="'+(i===0?"start":i===rows.length-1?"end":"middle")+'" x="'+x(i)+'" y="'+(base+19)+'">'+esc(r.origin.slice(5))+'</text>');
 return '<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Weekly historical sales and forecast interval">'+out+'</svg>';
}

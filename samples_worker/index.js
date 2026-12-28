// Register products and accepted versions here when their parsers are updated.
const products={TRST:{category:'储蓄险',versions:['TRST']},CIP2:{category:'单次保',versions:['CIP2']},CIM3:{category:'多次保',versions:['CIM3']}};
const keys={TRST:['age','term','annual_premium','summary','withdrawal_periods','withdrawal_totals','summary_rows_source_order','withdrawal_rows_source_order'],health:['age','sex','smoker','term','annual_premium','insured_amount','bonus','benefit_points','summary_rows_source_order']};
const reply=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store'}});
function auth(req,token){return typeof token==='string'&&token.length>=32&&req.headers.get('Authorization')==='Bearer '+token;}
function numeric(v){return typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1e14;}
function arr(v,n){return Array.isArray(v)&&v.length<=200&&v.every(r=>Array.isArray(r)&&r.length===n&&r.every(numeric));}
function valid(d){
 if(!d||Object.keys(d).length!==5||!Object.hasOwn(products,d.product_code)||!products[d.product_code].versions.includes(d.product_version)||d.category!==products[d.product_code].category||d.currency!=='USD'||!d.data||typeof d.data!=='object')return false;
 const p=d.data,k=keys[d.category==='储蓄险'?'TRST':'health'];
 if(Object.keys(p).length!==k.length||!k.every(x=>Object.hasOwn(p,x))||!Number.isInteger(p.age)||p.age<0||p.age>100||!Number.isInteger(p.term)||p.term<1||p.term>100||!numeric(p.annual_premium)||p.annual_premium<=0)return false;
 if(d.category==='储蓄险')return p.summary&&typeof p.summary==='object'&&!Array.isArray(p.summary)&&Object.keys(p.summary).every(k=>'ijklm'.includes(k)&&k.length===1&&numeric(p.summary[k]))&&arr(p.withdrawal_periods,3)&&(p.withdrawal_totals===null||(Array.isArray(p.withdrawal_totals)&&p.withdrawal_totals.length===3&&p.withdrawal_totals.every(numeric)))&&arr(p.summary_rows_source_order,6)&&p.summary_rows_source_order.length>0&&arr(p.withdrawal_rows_source_order,8);
 return ['男','女'].includes(p.sex)&&typeof p.smoker==='boolean'&&typeof p.bonus==='boolean'&&numeric(p.insured_amount)&&p.insured_amount>0&&arr(p.benefit_points,2)&&arr(p.summary_rows_source_order,9)&&p.summary_rows_source_order.length>0;
}
export default {async fetch(req,env){
 const url=new URL(req.url);
 try{
  if(url.pathname==='/v1/samples'&&req.method==='POST'){
   if(!auth(req,env.WRITE_TOKEN))return reply({ok:false},401);
   const declared=Number(req.headers.get('Content-Length')||0);if(declared>65536)return reply({ok:false},413);
   const text=await req.text();if(new TextEncoder().encode(text).length>65536)return reply({ok:false},413);
   const d=JSON.parse(text);if(!valid(d))return reply({ok:false},400);
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),x=>x.toString(16).padStart(2,'0')).join('');
   if(req.headers.get('X-Sample-ID')!==digest)return reply({ok:false},400);
   const r=await env.DB.prepare('INSERT OR IGNORE INTO samples(sample_id,product_code,product_version,category,currency,payload) VALUES(?,?,?,?,?,?)').bind(digest,d.product_code,d.product_version,d.category,d.currency,JSON.stringify(d.data)).run();
   return reply({ok:true,added:r.meta.changes===1});
  }
  if(url.pathname==='/v1/stats'&&req.method==='GET'){
   if(!auth(req,env.READ_TOKEN))return reply({ok:false},401);
   const result=await env.DB.prepare('SELECT product_code,product_version,COUNT(*) AS count,MAX(created_at) AS latest FROM samples GROUP BY product_code,product_version').all();
   return reply({ok:true,groups:result.results});
  }
  if(url.pathname==='/v1/samples'&&req.method==='GET'){
   if(!auth(req,env.READ_TOKEN))return reply({ok:false},401);
   const product=url.searchParams.get('product');if(!Object.hasOwn(products,product))return reply({ok:false},400);
   const cursor=url.searchParams.get('after')||'';if(cursor&&!/^[0-9a-f]{64}$/.test(cursor))return reply({ok:false},400);
   const result=await env.DB.prepare('SELECT sample_id,product_code,product_version,category,currency,payload,created_at FROM samples WHERE product_code=? AND sample_id>? ORDER BY sample_id LIMIT 50').bind(product,cursor).all();
   const rows=result.results.map(r=>({...r,payload:JSON.parse(r.payload)}));return reply({ok:true,rows,next:rows.length===50?rows.at(-1).sample_id:null});
  }
  return reply({ok:false},404);
 }catch{return reply({ok:false},500);}
}};

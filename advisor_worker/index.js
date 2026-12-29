// Independent access control for the adviser section. No sample read/write routes.
const enc = new TextEncoder();
const DAY = 86400, SESSION = 365 * DAY, ADMIN_SESSION = 8 * 3600;
const hex = bytes => [...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('');
const random = n => hex(crypto.getRandomValues(new Uint8Array(n)));
const digest = async s => hex(await crypto.subtle.digest('SHA-256',enc.encode(s)));
const now = () => Math.floor(Date.now()/1000);
const CODE = /^[0-9]{8}$/;
const unhex = s => Uint8Array.from(s.match(/../g), x=>parseInt(x,16));
const codeSecret = env => /^[a-f0-9]{64}$/.test(env.ADVISOR_CODE_KEY||'') ? env.ADVISOR_CODE_KEY : null;
function numericCode(){ const a=new Uint32Array(1); do{crypto.getRandomValues(a);}while(a[0]>=4200000000); return String(a[0]%100000000).padStart(8,'0'); }
async function codeKey(env){return crypto.subtle.importKey('raw',await crypto.subtle.digest('SHA-256',enc.encode('advisor-code-encryption:'+codeSecret(env))),{name:'AES-GCM'},false,['encrypt','decrypt']);}
async function seal(env,code,id){const iv=crypto.getRandomValues(new Uint8Array(12));return hex(iv)+'.'+hex(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:enc.encode(id)},await codeKey(env),enc.encode(code)));}
async function reveal(env,cipher,id){const [iv,data]=cipher.split('.');return new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:unhex(iv),additionalData:enc.encode(id)},await codeKey(env),unhex(data)));}
const TOKEN = /^[0-9a-f]{64}$/;
const headers = {'Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"};
const json = (d,status=200) => Response.json(d,{status,headers});
function secret(env){return typeof env.ADMIN_PASSWORD==='string'&&env.ADMIN_PASSWORD.length>=12?env.ADMIN_PASSWORD:null;}
async function hmac(key,content){const k=await crypto.subtle.importKey('raw',enc.encode(key),{name:'HMAC',hash:'SHA-256'},false,['sign']);return hex(await crypto.subtle.sign('HMAC',k,enc.encode(content)));}
async function equal(a,b){const [x,y]=await Promise.all([crypto.subtle.digest('SHA-256',enc.encode(a)),crypto.subtle.digest('SHA-256',enc.encode(b))]);const v=new Uint8Array(x),w=new Uint8Array(y);let diff=0;for(let i=0;i<v.length;i++)diff|=v[i]^w[i];return diff===0;}
async function authenticatedAdmin(req,env){
 const key=secret(env);if(!key)return null;
 const token=req.headers.get('Authorization')?.match(/^Bearer ([^ ]+)$/)?.[1]||'';
 const [expiry,nonce,signature,...extra]=token.split('.');
 if(extra.length||!/^\d{10}$/.test(expiry||'')||!TOKEN.test(nonce||'')||!TOKEN.test(signature||'')||Number(expiry)<=now()||Number(expiry)>now()+ADMIN_SESSION)return null;
 if(!await equal(signature,await hmac(key,'advisor-admin-api:'+expiry+'.'+nonce)))return null;
 const hash=await digest(token);
 const row=await env.DB.prepare('SELECT 1 AS valid FROM advisor_admin_sessions WHERE token_hash=? AND expires>?').bind(hash,now()).first();
 return row?hash:null;
}
async function body(req,max=4096){
 if(Number(req.headers.get('Content-Length')||0)>max)throw Error('body');
 if(!req.body)return '';
 // Read with a hard limit, including chunked requests.
 const reader=req.body.getReader();let parts=[],size=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>max){await reader.cancel();throw Error('body');}parts.push(value);}}finally{reader.releaseLock();}
 const buf=new Uint8Array(size);let p=0;for(const v of parts){buf.set(v,p);p+=v.length;}return new TextDecoder().decode(buf);
}
async function active(db,token){
 if(!TOKEN.test(token||''))return false;
 return !!(await db.prepare('SELECT s.expires FROM advisor_sessions s JOIN advisor_codes c ON c.id=s.code_id WHERE s.token_hash=? AND s.expires>? AND c.revoked IS NULL').bind(await digest(token),now()).first());
}
export default {async fetch(req,env){
 const url=new URL(req.url),p=url.pathname,db=env.DB;
 try{
  if(p==='/health'&&req.method==='GET')return json({ok:true});
  if(p==='/v1/features'&&req.method==='POST'){
   const row=await db.prepare("SELECT enabled FROM advisor_features WHERE name='estimate'").first();
   return json({ok:true,estimate_enabled:row?.enabled===1});
  }
  if(p==='/v1/activate'&&req.method==='POST'){
   let d;try{d=JSON.parse(await body(req,512));}catch{return json({ok:false},400);}
   const code=typeof d?.code==='string'?d.code.trim():'';
   if(!CODE.test(code))return json({ok:false},401);
   if(!codeSecret(env))return json({ok:false},503);
   // Bounded attempts across both individual sources and distributed guessing.
   const t=now(),ipEnd=(Math.floor(t/900)+1)*900,globalEnd=(Math.floor(t/3600)+1)*3600;
   const ipBucket=await hmac(codeSecret(env),'activate:'+ipEnd+':'+(req.headers.get('CF-Connecting-IP')||'unknown'));
   const bump=(bucket,end,limit)=>db.prepare('INSERT INTO advisor_activation_attempts(bucket,count,expires) VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 WHERE count<? RETURNING count').bind(bucket,end,limit);
   const attempts=await db.batch([db.prepare('DELETE FROM advisor_activation_attempts WHERE expires<=?').bind(t),bump(ipBucket,ipEnd,30)]);
   if(!attempts[1].results.length)return json({ok:false},429);
   if(!await bump('global:'+globalEnd,globalEnd,200).first())return json({ok:false},429);
   const r=await db.prepare('SELECT id FROM advisor_codes WHERE code_hash=? AND revoked IS NULL AND code_cipher IS NOT NULL').bind(await hmac(codeSecret(env),'advisor-code:'+code)).first();
   if(!r)return json({ok:false},401);
   const token=random(32),expiry=now()+SESSION;
   // Prevent stale or revoked codes from creating usable sessions; sessions verified by live join.
   await db.prepare('INSERT INTO advisor_sessions(token_hash,code_id,expires) SELECT ?,id,? FROM advisor_codes WHERE id=? AND revoked IS NULL').bind(await digest(token),expiry,r.id).run();
   return json({ok:true,token,expires:expiry});
  }
  if(p==='/v1/session'&&req.method==='POST'){
   const token=req.headers.get('Authorization')?.replace(/^Bearer /,'')||'';
   return (await active(db,token))?json({ok:true}):json({ok:false},401);
  }
  if(p==='/v1/logout'&&req.method==='POST'){
   const token=req.headers.get('Authorization')?.replace(/^Bearer /,'')||'';
   if(TOKEN.test(token))await db.prepare('DELETE FROM advisor_sessions WHERE token_hash=?').bind(await digest(token)).run();
   return json({ok:true});
  }
  // The old browser form is retired. Its bookmark goes to the same-domain admin UI.
  if(p==='/admin'&&req.method==='GET')return new Response(null,{status:302,headers:{...headers,Location:'https://insurance-tool-tool.streamlit.app/admin'}});
  if(!p.startsWith('/v1/admin/'))return json({ok:false},404);
  if(req.method!=='POST')return json({ok:false},405);
  if(!secret(env))return json({ok:false},503);
  // No cross-origin browser form or cookies: Streamlit server calls this JSON API
  // and sends a separate, non-ambient bearer token on each privileged request.
  if(!(req.headers.get('Content-Type')||'').toLowerCase().startsWith('application/json'))return json({ok:false},415);
  let d;try{d=JSON.parse(await body(req,4096));}catch{return json({ok:false},400);}
  if(!d||typeof d!=='object'||Array.isArray(d))return json({ok:false},400);
  if(p==='/v1/admin/login'){
   const pass=typeof d.password==='string'?d.password:'';
   if(!pass||pass.length>256)return json({ok:false},401);
   const end=(Math.floor(now()/900)+1)*900;
   const bucket=await hmac(secret(env),'admin-limit:'+end+':'+(req.headers.get('CF-Connecting-IP')||'unknown'));
   const attempt=await db.prepare('INSERT INTO advisor_admin_attempts(bucket,count,expires) VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 WHERE count<5 RETURNING count').bind(bucket,end).first();
   if(!attempt)return json({ok:false},429);
   if(!await equal(pass,secret(env)))return json({ok:false},401);
   const expiry=now()+ADMIN_SESSION,nonce=random(32);
   const sig=await hmac(secret(env),'advisor-admin-api:'+expiry+'.'+nonce);
   const token=expiry+'.'+nonce+'.'+sig;
   await db.batch([
     db.prepare('DELETE FROM advisor_admin_attempts WHERE expires<? OR bucket=?').bind(now(),bucket),
     db.prepare('DELETE FROM advisor_admin_sessions WHERE expires<=?').bind(now()),
     db.prepare('INSERT INTO advisor_admin_sessions(token_hash,expires) VALUES(?,?)').bind(await digest(token),expiry)
   ]);
   return json({ok:true,token,expires:expiry});
  }
  const adminHash=await authenticatedAdmin(req,env);
  if(!adminHash)return json({ok:false},401);
  if(p==='/v1/admin/features'){
   const row=await db.prepare("SELECT enabled FROM advisor_features WHERE name='estimate'").first();
   return json({ok:true,estimate_enabled:row?.enabled===1});
  }
  if(p==='/v1/admin/features/update'){
   if(typeof d.estimate_enabled!=='boolean')return json({ok:false},400);
   await db.prepare("INSERT INTO advisor_features(name,enabled) VALUES('estimate',?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled").bind(d.estimate_enabled?1:0).run();
   return json({ok:true,estimate_enabled:d.estimate_enabled});
  }
  if(p==='/v1/admin/list'){
   if(!codeSecret(env))return json({ok:false},503);
   const rows=await db.prepare('SELECT id,label,created,revoked,code_cipher FROM advisor_codes ORDER BY created DESC,id DESC').all();
   const list=[];for(const {code_cipher,...row} of rows.results){list.push({...row,code:!row.revoked&&code_cipher?await reveal(env,code_cipher,row.id):null});}
   return json({ok:true,rows:list});
  }
  if(p==='/v1/admin/create'){
   const label=typeof d.label==='string'?d.label.trim():'',id=typeof d.nonce==='string'?d.nonce:'';
   if(!/^[0-9a-f]{32}$/.test(id)||!label||label.length>80)return json({ok:false},400);
   if(!codeSecret(env))return json({ok:false},503);
   if(await db.prepare('SELECT 1 FROM advisor_codes WHERE id=?').bind(id).first())return json({ok:false},409);
   for(let i=0;i<12;i++){
    const code=numericCode();
    const created=await db.prepare('INSERT OR IGNORE INTO advisor_codes(id,code_hash,label,created,code_cipher) VALUES(?,?,?,?,?)').bind(id,await hmac(codeSecret(env),'advisor-code:'+code),label,now(),await seal(env,code,id)).run();
    if(created.meta.changes===1)return json({ok:true,code});
   }
   return json({ok:false},409);
  }
  if(p==='/v1/admin/revoke'){
   const id=typeof d.id==='string'?d.id:'';
   if(!/^[0-9a-f]{32}$/.test(id))return json({ok:false},400);
   await db.batch([db.prepare('UPDATE advisor_codes SET revoked=?,code_cipher=NULL WHERE id=? AND revoked IS NULL').bind(now(),id),db.prepare('DELETE FROM advisor_sessions WHERE code_id=?').bind(id)]);
   return json({ok:true});
  }
  if(p==='/v1/admin/logout'){
   await db.prepare('DELETE FROM advisor_admin_sessions WHERE token_hash=?').bind(adminHash).run();
   return json({ok:true});
  }
  return json({ok:false},404);
 }catch{return json({ok:false},503);}
}};

// Independent access control for the adviser section. No sample read/write routes.
const enc = new TextEncoder();
const DAY = 86400, SESSION = 365 * DAY, ADMIN_SESSION = 8 * 3600;
const hex = bytes => [...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('');
const random = n => hex(crypto.getRandomValues(new Uint8Array(n)));
const digest = async s => hex(await crypto.subtle.digest('SHA-256',enc.encode(s)));
const now = () => Math.floor(Date.now()/1000);
const CODE = /^BYI-[0-9A-F]{8}-[0-9A-F]{8}-[0-9A-F]{8}-[0-9A-F]{8}$/;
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
  if(p==='/v1/activate'&&req.method==='POST'){
   let d;try{d=JSON.parse(await body(req,512));}catch{return json({ok:false},400);}
   const code=typeof d?.code==='string'?d.code.trim().toUpperCase():'';
   if(!CODE.test(code))return json({ok:false},401);
   const r=await db.prepare('SELECT id FROM advisor_codes WHERE code_hash=? AND revoked IS NULL').bind(await digest(code)).first();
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
  if(p==='/v1/admin/list'){
   const rows=await db.prepare('SELECT id,label,created,revoked FROM advisor_codes ORDER BY created DESC,id DESC').all();
   return json({ok:true,rows:rows.results});
  }
  if(p==='/v1/admin/create'){
   const label=typeof d.label==='string'?d.label.trim():'',id=typeof d.nonce==='string'?d.nonce:'';
   if(!/^[0-9a-f]{32}$/.test(id)||!label||label.length>80)return json({ok:false},400);
   const code='BYI-'+random(16).toUpperCase().match(/.{8}/g).join('-');
   const created=await db.prepare('INSERT OR IGNORE INTO advisor_codes(id,code_hash,label,created) VALUES(?,?,?,?)').bind(id,await digest(code),label,now()).run();
   return created.meta.changes===1?json({ok:true,code}):json({ok:false},409);
  }
  if(p==='/v1/admin/revoke'){
   const id=typeof d.id==='string'?d.id:'';
   if(!/^[0-9a-f]{32}$/.test(id))return json({ok:false},400);
   await db.batch([db.prepare('UPDATE advisor_codes SET revoked=? WHERE id=? AND revoked IS NULL').bind(now(),id),db.prepare('DELETE FROM advisor_sessions WHERE code_id=?').bind(id)]);
   return json({ok:true});
  }
  if(p==='/v1/admin/logout'){
   await db.prepare('DELETE FROM advisor_admin_sessions WHERE token_hash=?').bind(adminHash).run();
   return json({ok:true});
  }
  return json({ok:false},404);
 }catch{return json({ok:false},503);}
}};

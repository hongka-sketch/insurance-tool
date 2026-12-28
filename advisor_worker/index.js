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
const safe = v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const html = (body,status=200,extra={})=>new Response(`<!doctype html><html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>保险易 · 保险企业家成长中心管理</title><style>body{font:16px/1.6 system-ui,sans-serif;background:#f2f5f9;color:#172940;margin:0;padding:20px}main{max-width:780px;margin:auto}section{background:#fff;border:1px solid #dce4ee;border-radius:14px;padding:22px;margin:16px 0}input,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #aab9ca;box-sizing:border-box}input{width:100%;margin:8px 0}button{background:#235d8a;color:white;border:none;cursor:pointer}button.danger{background:#a33c32}small{color:#617084}code{display:block;overflow-wrap:anywhere;background:#edf4e9;padding:12px;text-align:center;font-size:20px;color:#265e34;user-select:all}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px;border-bottom:1px solid #e0e6ef;word-break:break-word}a{color:#245d8b}h1,h2{line-height:1.3}</style><main><h1>保险企业家成长中心 · 管理后台</h1>${body}</main></html>`,{status,headers:{...headers,'Content-Type':'text/html; charset=utf-8',...extra}});
function redirect(extra={}){return new Response(null,{status:303,headers:{...headers,Location:'/admin',...extra}});}
function cookie(v,maxAge){return `__Host-advisor_admin=${v}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${maxAge}`;}
function secret(env){return typeof env.ADMIN_PASSWORD==='string'&&env.ADMIN_PASSWORD.length>=12?env.ADMIN_PASSWORD:null;}
async function hmac(key,content){const k=await crypto.subtle.importKey('raw',enc.encode(key),{name:'HMAC',hash:'SHA-256'},false,['sign']);return hex(await crypto.subtle.sign('HMAC',k,enc.encode(content)));}
async function equal(a,b){const [x,y]=await Promise.all([crypto.subtle.digest('SHA-256',enc.encode(a)),crypto.subtle.digest('SHA-256',enc.encode(b))]);const v=new Uint8Array(x),w=new Uint8Array(y);let diff=0;for(let i=0;i<v.length;i++)diff|=v[i]^w[i];return diff===0;}
async function admin(req,env){
 const key=secret(env);if(!key)return false;
 const token=req.headers.get('Cookie')?.match(/(?:^|;\s*)__Host-advisor_admin=([^;]+)/)?.[1]||'';
 const [expiry,nonce,signature,...extra]=token.split('.');
 if(extra.length||!/^\d{10}$/.test(expiry||'')||!TOKEN.test(nonce||'')||!TOKEN.test(signature||'')||Number(expiry)<=now()||Number(expiry)>now()+ADMIN_SESSION)return false;
 return equal(signature,await hmac(key,'advisor-admin:'+expiry+'.'+nonce));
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
const login = (msg='')=>html(`<section><p>仅限管理员。使用你在终端设置的后台密码登录。</p>${msg?'<p role="alert">'+safe(msg)+'</p>':''}<form method="post" action="/admin/login"><label for="password">后台密码</label><input id="password" name="password" type="password" autocomplete="current-password" maxlength="256" required><button>登录</button></form></section>`);
async function management(db,message='',newCode=''){
 const result=await db.prepare('SELECT id,label,created,revoked FROM advisor_codes ORDER BY created DESC,id DESC').all();
 const rows=result.results.map(r=>`<tr><td>${safe(r.label)}</td><td>${new Date(r.created*1000).toISOString().slice(0,10)}</td><td>${r.revoked?'已撤销':'有效'}</td><td>${r.revoked?'—':`<form method="post" action="/admin/revoke"><input type="hidden" name="id" value="${safe(r.id)}"><button class="danger">撤销</button></form>`}</td></tr>`).join('');
 return html(`<section><h2>生成激活码</h2><p>每位顾问使用独立激活码；不限制设备。每台设备激活后可保留365天登录。撤销后其所有设备的访问凭证失效。</p>${message?'<p role="status">'+safe(message)+'</p>':''}${newCode?'<p><strong>新激活码（仅此处显示，请复制后私下发给对应顾问）</strong></p><code>'+safe(newCode)+'</code>':''}<form method="post" action="/admin/create"><input type="hidden" name="nonce" value="${random(16)}"><label for="label">对应人员姓名或备注</label><input name="label" id="label" maxlength="80" required placeholder="例如：某位团队成员"><button>生成激活码</button></form></section><section><h2>激活码记录（${result.results.length}）</h2><div style="overflow:auto"><table><tr><th>对应人员</th><th>生成日期</th><th>状态</th><th>操作</th></tr>${rows||'<tr><td colspan="4">尚未生成激活码</td></tr>'}</table></div><p><small>后台只存激活码校验值，不存明文。如忘记，请撤销旧码并生成新码。</small></p></section><form method="post" action="/admin/logout"><button>退出后台</button></form>`);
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
  if(!p.startsWith('/admin'))return json({ok:false},404);
  if(!secret(env))return html('<section>后台密码尚未设置或不足12位。请管理员通过终端设置。未设置前不能创建激活码。</section>',503);
  if(req.method==='POST'&&req.headers.get('Origin')!==url.origin)return html('<section>请求来源不正确。</section>',403);
  if(p==='/admin/login'&&req.method==='POST'){
   // Limit attempts per IP per 15-minute window; store only a keyed hash.
   const end=(Math.floor(now()/900)+1)*900;
   const bucket=await hmac(secret(env),'admin-limit:'+end+':'+(req.headers.get('CF-Connecting-IP')||'unknown'));
   const attempt=await db.prepare('INSERT INTO advisor_admin_attempts(bucket,count,expires) VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 WHERE count<5 RETURNING count').bind(bucket,end).first();
   if(!attempt)return html('<section>尝试过多，请稍后再试。</section>',429);
   const f=new URLSearchParams(await body(req,2048));
   const pass=f.get('password')||'';
   if(!await equal(pass,secret(env))){
    return login('密码不正确。');
   }
   await db.batch([db.prepare('DELETE FROM advisor_admin_attempts WHERE expires<? OR bucket=?').bind(now(),bucket),db.prepare('DELETE FROM advisor_sessions WHERE expires<=?').bind(now())]);
   const expiry=now()+ADMIN_SESSION,nonce=random(32),sig=await hmac(secret(env),'advisor-admin:'+expiry+'.'+nonce);
   return redirect({'Set-Cookie':cookie(expiry+'.'+nonce+'.'+sig,ADMIN_SESSION)});
  }
  const authenticated=await admin(req,env);
  if(!authenticated)return req.method==='GET'&&p==='/admin'?login():html('<section>请先登录。 <a href="/admin">返回登录</a></section>',401);
  if(p==='/admin'&&req.method==='GET')return management(db);
  if(p==='/admin/create'&&req.method==='POST'){
   const f=new URLSearchParams(await body(req,2048)),label=(f.get('label')||'').trim(),id=f.get('nonce')||'';
   if(!/^[0-9a-f]{32}$/.test(id)||!label||label.length>80)return management(db,'请填写有效的人员备注。');
   const code='BYI-'+random(16).toUpperCase().match(/.{8}/g).join('-');
   const created=await db.prepare('INSERT OR IGNORE INTO advisor_codes(id,code_hash,label,created) VALUES(?,?,?,?)').bind(id,await digest(code),label,now()).run();
   return created.meta.changes===1?management(db,'已生成。',code):management(db,'这次生成请求已处理；如需新码，请重新填写。');
  }
  if(p==='/admin/revoke'&&req.method==='POST'){
   const f=new URLSearchParams(await body(req,2048)),id=f.get('id')||'';
   if(!/^[0-9a-f]{32}$/.test(id))return html('<section>无效记录。</section>',400);
   await db.batch([db.prepare('UPDATE advisor_codes SET revoked=? WHERE id=? AND revoked IS NULL').bind(now(),id),db.prepare('DELETE FROM advisor_sessions WHERE code_id=?').bind(id)]);
   return redirect();
  }
  if(p==='/admin/logout'&&req.method==='POST')return redirect({'Set-Cookie':cookie('',0)});
  return json({ok:false},404);
 }catch{return p.startsWith('/admin')?html('<section>暂时无法处理，请稍后重试。</section>',503):json({ok:false},503);}
}};

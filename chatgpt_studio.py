"""Sign in with ChatGPT, official OSS client flow, Windows local runtime."""
import os,json,time,uuid,threading,secrets,hashlib,base64,webbrowser,importlib.util
from pathlib import Path
from urllib.parse import urlencode,urlsplit,parse_qs
from http.server import HTTPServer,BaseHTTPRequestHandler
AUTH='https://auth.openai.com'
RESOURCE='https://api.openai.com/v1'
TOKEN=AUTH+'/api/accounts/oauth/token'
SCOPE='openid profile email offline_access resource.invoke chatgpt.tokens.use.direct'
ROOT=Path(os.getenv('STUDIO_CHATGPT_DIR',str(Path.home()/'.china-video-studio'/'chatgpt')))
LOCK=threading.RLock()
PENDING=False
MESSAGE=''
CATALOG={}
class StudioError(Exception):pass
def ready():
    mods=['requests','jwt','win32crypt'] if os.name=='nt' else ['requests','jwt','keyring']
    return all(importlib.util.find_spec(m) is not None for m in mods)
def read_state():
    if not ready():raise StudioError('Chạy INSTALL-CHATGPT.bat rồi mở lại Studio.')
    if os.name=='nt':
        import win32crypt
        p=ROOT/'profiles.dpapi'
        raw=win32crypt.CryptUnprotectData(p.read_bytes(),None,None,None,0)[1].decode() if p.exists() else None
    else:
        import keyring
        raw=keyring.get_password('ChinaVideoStudio.ChatGPT','profiles')
    return json.loads(raw) if raw else {'host_id':'urn:uuid:'+str(uuid.uuid4()),'active':None,'profiles':{}}
def write_state(state):
    raw=json.dumps(state,ensure_ascii=False).encode()
    if os.name=='nt':
        import win32crypt
        ROOT.mkdir(parents=True,exist_ok=True)
        tmp=ROOT/('profiles-'+uuid.uuid4().hex+'.tmp')
        try:
            tmp.write_bytes(win32crypt.CryptProtectData(raw,'China Video Studio ChatGPT',None,None,None,0))
            os.replace(tmp,ROOT/'profiles.dpapi')
        finally:tmp.unlink(missing_ok=True)
    else:
        import keyring
        keyring.set_password('ChinaVideoStudio.ChatGPT','profiles',raw.decode())
def req(method,url,**kw):
    import requests
    try:r=requests.request(method,url,timeout=(15,120),allow_redirects=False,**kw)
    except requests.RequestException:raise StudioError('Không kết nối được dịch vụ. Kiểm tra Internet hoặc Ollama.')
    if not 200<=r.status_code<300:
        code=r.status_code;r.close()
        if code in (401,403):raise StudioError('Không được cấp quyền hoặc phiên đã hết hạn. Kiểm tra gói ChatGPT/workspace và kết nối lại.')
        if code==429:raise StudioError('Đã chạm giới hạn sử dụng. Xem Settings → Usage trong ChatGPT.')
        raise StudioError('Dịch vụ trả HTTP '+str(code)+'. Kiểm tra cấu hình, quyền và thử lại.')
    return r
def status():
    with LOCK:
        if not ready():return {'installed':False,'profiles':[],'message':'Chạy INSTALL-CHATGPT.bat.'}
        s=read_state();entries=[]
        for key,p in s['profiles'].items():
            entries.append({'id':key,'email':p.get('email','Tài khoản ChatGPT'),'connected':bool(p.get('access_token')),'sharing':'chatgpt.tokens.use.direct' in p.get('scopes',[]) and bool(p.get('access_token'))})
        return {'installed':True,'profiles':entries,'active':s.get('active'),'pending':PENDING,'message':MESSAGE}
def verify_id(token,client,nonce):
    import jwt
    d=req('GET',AUTH+'/.well-known/openid-configuration').json()
    if d.get('issuer')!=AUTH:raise StudioError('Issuer không đúng.')
    jwks=d.get('jwks_uri','');url=urlsplit(jwks)
    if url.scheme!='https' or url.hostname!='auth.openai.com':raise StudioError('JWKS không hợp lệ.')
    key=jwt.PyJWKClient(jwks,timeout=15).get_signing_key_from_jwt(token)
    claims=jwt.decode(token,key.key,algorithms=['RS256'],audience=client,issuer=AUTH,options={'require':['exp','iss','aud','sub','nonce']})
    if not secrets.compare_digest(str(claims['nonce']),nonce):raise StudioError('Nonce không khớp.')
    return claims
def apply_tokens(profile,t):
    if not isinstance(t.get('access_token'),str) or not t.get('access_token'):raise StudioError('Thiếu thông tin OAuth.')
    for k in ('access_token','refresh_token','id_token'):
        if t.get(k):profile[k]=t[k]
    if isinstance(t.get('scope'),str):profile['scopes']=t['scope'].split()
    profile['expires_at']=time.time()+float(t.get('expires_in',3600))
    return profile
def start_login(profile_id=None):
    global PENDING,MESSAGE
    with LOCK:
        if PENDING:raise StudioError('Đang có phiên cấp quyền. Hoàn tất hoặc chờ hết hạn.')
        s=read_state();write_state(s)
        old=s['profiles'].get(profile_id) if profile_id else None
        if profile_id and not old:raise StudioError('Tài khoản không tồn tại.')
        PENDING=True;MESSAGE='Đang chờ bạn cấp quyền trong trình duyệt.'
    def run():
        global PENDING,MESSAGE
        server=None
        try:
            state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64)
            challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
            result={}
            class Callback(BaseHTTPRequestHandler):
                def log_message(self,*a):pass
                def do_GET(self):
                    u=urlsplit(self.path)
                    if u.path!='/auth/callback' or self.headers.get('Host')!='127.0.0.1:'+str(self.server.server_port):
                        self.send_error(404);return
                    q=parse_qs(u.query,keep_blank_values=True)
                    if len(q.get('state',[]))!=1 or not secrets.compare_digest(q['state'][0],state):
                        self.send_error(400,'State mismatch');return
                    result.update({k:v[0] for k,v in q.items() if len(v)==1})
                    msg='Đã nhận phản hồi. Quay lại China Video Studio để xem kết quả.'
                    b=('<meta charset="utf-8"><title>China Video Studio</title><p>'+msg+'</p>').encode()
                    self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
            server=HTTPServer(('127.0.0.1',0),Callback);server.timeout=1
            redirect='http://127.0.0.1:'+str(server.server_port)+'/auth/callback'
            client=old['client_id'] if old else 'dynamic_agent_client'
            params={'client_id':client,'ext_agent_host_id':s['host_id'],'response_type':'code','redirect_uri':redirect,'scope':SCOPE,'resource':RESOURCE,'state':state,'nonce':nonce,'code_challenge_method':'S256','code_challenge':challenge}
            if not old:params['agent_name_hint']='China Video Studio AI'
            elif old.get('id_token'):params['id_token_hint']=old['id_token']
            if not webbrowser.open(AUTH+'/api/accounts/authorize?'+urlencode(params)):raise StudioError('Không mở được trình duyệt mặc định.')
            until=time.monotonic()+240
            while not result and time.monotonic()<until:server.handle_request()
            if not result:raise StudioError('Hết thời gian cấp quyền. Thử lại.')
            if result.get('error'):raise StudioError('Bạn đã hủy hoặc tài khoản không được cấp quyền.')
            issued=result.get('client_id',client if old else '')
            if not issued or issued=='dynamic_agent_client' or (old and issued!=client) or not result.get('code'):raise StudioError('Phản hồi đăng ký không đầy đủ.')
            t=req('POST',TOKEN,data={'grant_type':'authorization_code','client_id':issued,'code':result['code'],'code_verifier':verifier,'redirect_uri':redirect,'resource':RESOURCE}).json()
            claims=verify_id(t['id_token'],issued,nonce)
            if old and claims['sub']!=old['subject']:raise StudioError('Tài khoản xác minh không khớp.')
            p={'client_id':issued,'subject':claims['sub'],'email':claims.get('email','Tài khoản ChatGPT'),'scopes':[]}
            apply_tokens(p,t)
            with LOCK:
                current=read_state()
                previous=current['profiles'].get(issued)
                if previous and previous['subject']!=p['subject']:raise StudioError('Đăng ký không khớp.')
                current['profiles'][issued]=p;current['active']=issued;write_state(current);CATALOG.pop(issued,None)
                MESSAGE='Đã xác minh tài khoản.' if 'chatgpt.tokens.use.direct' in p['scopes'] else 'Đã đăng nhập nhưng chưa được cấp quyền sử dụng gói ChatGPT.'
        except StudioError as e:MESSAGE=str(e)
        except Exception as e:MESSAGE='Không hoàn tất xác minh ('+type(e).__name__+'). Kiểm tra quyền workspace rồi thử lại.'
        finally:
            if server:server.server_close()
            with LOCK:PENDING=False
    threading.Thread(target=run,daemon=True).start()
    return {'message':MESSAGE}
def select_profile(pid):
    global MESSAGE
    with LOCK:
        s=read_state()
        if pid not in s['profiles']:raise StudioError('Không tìm thấy tài khoản.')
        s['active']=pid;write_state(s);MESSAGE=''
    return status()
def disconnect(pid):
    global MESSAGE
    with LOCK:
        if PENDING:raise StudioError('Chờ hoàn tất phiên cấp quyền.')
        s=read_state();p=s['profiles'].get(pid)
        if not p:raise StudioError('Không tìm thấy tài khoản.')
        confirmed=False
        if p.get('refresh_token'):
            try:
                u=req('GET',AUTH+'/.well-known/openid-configuration').json()['revocation_endpoint']
                parsed=urlsplit(u)
                if parsed.scheme!='https' or parsed.hostname!='auth.openai.com':raise StudioError('Endpoint không hợp lệ.')
                req('POST',u,data={'token':p['refresh_token'],'token_type_hint':'refresh_token','client_id':p['client_id']}).close();confirmed=True
            except Exception:pass
        for k in ('access_token','refresh_token','id_token','expires_at','scopes'):p.pop(k,None)
        CATALOG.pop(pid,None);write_state(s)
        MESSAGE='Đã đăng xuất và thu hồi phiên.' if confirmed else 'Đã xóa phiên trên máy. Chưa xác nhận thu hồi từ xa; ngắt trong ChatGPT Settings.'
    return {'message':MESSAGE}
def get_access(pid):
    with LOCK:
        s=read_state()
        if s.get('active')!=pid:raise StudioError('Chọn lại tài khoản đang dùng.')
        p=s['profiles'].get(pid,{})
        if 'chatgpt.tokens.use.direct' not in p.get('scopes',[]) or not p.get('access_token'):raise StudioError('Cần kết nối và cho phép dùng gói ChatGPT.')
        if time.time()>p.get('expires_at',0)-90:
            if not p.get('refresh_token'):raise StudioError('Phiên hết hạn. Cấp quyền lại.')
            t=req('POST',TOKEN,data={'grant_type':'refresh_token','client_id':p['client_id'],'refresh_token':p['refresh_token'],'resource':RESOURCE}).json()
            apply_tokens(p,t);write_state(s)
            if 'chatgpt.tokens.use.direct' not in p.get('scopes',[]):raise StudioError('Quyền sử dụng gói đã mất.')
        return p['access_token']
def models(pid):
    access=get_access(pid)
    r=req('GET',RESOURCE+'/models',headers={'Authorization':'Bearer '+access}).json()
    rows=[{'id':m['slug'],'name':m.get('display_name',m['slug'])} for m in r.get('models',[]) if m.get('visibility')=='list' and m.get('slug')]
    with LOCK:CATALOG[pid]={m['id'] for m in rows}
    return {'models':rows}
def consume_lines(lines):
    chunks=[];done=False
    for line in lines:
        if isinstance(line,bytes):line=line.decode('utf-8')
        if not line.startswith('data:'):continue
        raw=line[5:].strip()
        if not raw or raw=='[DONE]':continue
        e=json.loads(raw);typ=e.get('type')
        if typ=='response.output_text.delta':chunks.append(e.get('delta',''))
        elif typ=='response.completed':done=True;break
        elif typ in ('response.failed','response.incomplete','error'):raise StudioError('AI chưa hoàn tất yêu cầu. Kiểm tra hạn mức hoặc thử lại.')
    if not done:raise StudioError('Luồng AI kết thúc trước khi hoàn thành.')
    text=''.join(chunks).strip()
    if not text:raise StudioError('AI không trả văn bản.')
    return text
def generate(data):
    prompt=data.get('prompt','')
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>25000:raise StudioError('Nội dung từ 1 đến 25.000 ký tự.')
    provider=data.get('provider')
    if provider=='ollama':
        # Loopback only; local models may not be installed yet.
        model=os.getenv('OLLAMA_MODEL','qwen2.5:3b')
        import urllib.request
        request=urllib.request.Request('http://127.0.0.1:11434/api/generate',json.dumps({'model':model,'prompt':prompt,'stream':False}).encode(),{'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=300) as r:text=json.load(r).get('response','')
        except Exception:raise StudioError('Chưa kết nối Ollama. Mở Ollama và chạy ollama pull '+model+'.')
        if not text.strip():raise StudioError('Ollama không trả văn bản.')
        return {'text':text,'provider':'Ollama · '+model}
    if provider!='chatgpt':raise StudioError('Chọn công cụ AI.')
    pid=data.get('account');model=data.get('model')
    if not isinstance(pid,str) or not isinstance(model,str):raise StudioError('Chọn tài khoản và model.')
    if model not in CATALOG.get(pid,set()):raise StudioError('Tải danh sách model rồi chọn một model được cấp quyền.')
    access=get_access(pid)
    with req('POST',RESOURCE+'/responses',headers={'Authorization':'Bearer '+access},json={'model':model,'input':[{'role':'user','content':prompt}],'store':False,'stream':True},stream=True) as r:
        text=consume_lines(r.iter_lines())
    return {'text':text,'provider':'ChatGPT · '+model}

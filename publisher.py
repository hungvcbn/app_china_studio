"""Local publishing queue. Only official APIs; credentials in OS keyring."""
import os, json, sqlite3, time, uuid, threading, shutil, subprocess
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(os.getenv('STUDIO_PUBLISH_DIR',str(Path.home()/'.china-video-studio'/'publish')))
PLATFORMS=('youtube','facebook','tiktok')
SCOPES=['https://www.googleapis.com/auth/youtube.upload','https://www.googleapis.com/auth/youtube.readonly']
AUTH={}
class PublishError(Exception): pass
def db():
    ROOT.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(ROOT/'queue.db',timeout=15);c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS channels(platform TEXT PRIMARY KEY,id TEXT,name TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,platform TEXT,channel TEXT,title TEXT,description TEXT, due REAL,publish_at REAL,privacy TEXT,state TEXT,detail TEXT, synthetic INTEGER DEFAULT 0)')
    if 'synthetic' not in [r['name'] for r in c.execute('PRAGMA table_info(jobs)')]:c.execute('ALTER TABLE jobs ADD COLUMN synthetic INTEGER DEFAULT 0')
    return c
def secret(p, value=None):
    import keyring
    if value is not None: keyring.set_password('ChinaVideoStudio',p,value)
    else: return keyring.get_password('ChinaVideoStudio',p)
def install_status():
    import importlib.util
    return all(importlib.util.find_spec(x) for x in ['requests','keyring','googleapiclient','google_auth_oauthlib'])
def channel(p):
    with db() as c:return c.execute('SELECT * FROM channels WHERE platform=?',(p,)).fetchone()
def record(p,id,name,token):
    if not id:raise PublishError('Không xác minh được ID kênh.')
    secret(p,token)
    with db() as c:c.execute('INSERT OR REPLACE INTO channels VALUES (?,?,?)',(p,str(id),str(name)))
def call(method,url,**kw):
    import requests
    try:r=requests.request(method,url,timeout=(15,300),allow_redirects=False,**kw)
    except requests.RequestException:raise PublishError('Kết nối API gián đoạn. Kiểm tra nền tảng trước khi thử lại.')
    if not 200<=r.status_code<300:raise PublishError('API trả HTTP '+str(r.status_code)+'. Kiểm tra quyền, token hoặc giới hạn nền tảng.')
    if not r.content:return {}
    try:return r.json()
    except ValueError:return {}
def youtube_client(token):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    cred=Credentials.from_authorized_user_info(json.loads(token),SCOPES)
    if not cred.valid:
        cred.refresh(Request());secret('youtube',cred.to_json())
    return build('youtube','v3',credentials=cred,cache_discovery=False)
def connect(data):
    p=data.get('platform')
    if p not in PLATFORMS:raise PublishError('Nền tảng không hợp lệ.')
    if not install_status():raise PublishError('Chạy INSTALL-PUBLISH.bat trước.')
    if p=='youtube':
        if AUTH.get(p)=='Đang chờ cấp quyền Google':raise PublishError('Đã có cửa sổ cấp quyền.')
        config=data.get('config')
        if not isinstance(config,dict) or 'installed' not in config:raise PublishError('Cần JSON OAuth loại Desktop app từ Google Cloud.')
        AUTH[p]='Đang chờ cấp quyền Google'
        def auth():
            try:
                from google_auth_oauthlib.flow import InstalledAppFlow
                flow=InstalledAppFlow.from_client_config(config,SCOPES)
                cred=flow.run_local_server(port=0,open_browser=True,timeout_seconds=180,prompt='consent')
                from googleapiclient.discovery import build
                client=build('youtube','v3',credentials=cred,cache_discovery=False)
                items=client.channels().list(part='snippet',mine=True).execute().get('items',[])
                if not items:raise PublishError('Không tìm thấy kênh')
                row=items[0];record(p,row['id'],row['snippet']['title'],cred.to_json());AUTH[p]='Đã xác minh kênh'
            except Exception:AUTH[p]='Cấp quyền thất bại hoặc bị hủy. Kiểm tra cấu hình OAuth.'
        threading.Thread(target=auth,daemon=True).start()
        return {'message':AUTH[p]}
    token=str(data.get('token','')).strip()
    if not token:raise PublishError('Thiếu access token chính thức.')
    headers={'Authorization':'Bearer '+token}
    if p=='facebook':
        info=call('GET','https://graph.facebook.com/v27.0/me',headers=headers,params={'fields':'id,name'})
        expected=str(data.get('page','')).strip()
        if not expected or info.get('id')!=expected:raise PublishError('Page ID không khớp với token.')
        test=call('GET','https://graph.facebook.com/v27.0/'+expected,headers=headers,params={'fields':'id,name,category'})
        if not test.get('category'):raise PublishError('Token phải thuộc Facebook Page, không phải hồ sơ cá nhân.')
        record(p,expected,info.get('name',expected),token)
    else:
        result=call('GET','https://open.tiktokapis.com/v2/user/info/',headers=headers,params={'fields':'open_id,display_name'})
        if result.get('error',{}).get('code')!='ok':raise PublishError('Không xác minh được TikTok; cần quyền user.info.basic.')
        info=result.get('data',{}).get('user',{});record(p,info.get('open_id'),info.get('display_name','TikTok'),token)
    return {'message':'Đã xác minh tài khoản. Quyền đăng sẽ được API kiểm tra khi gửi.'}
def disconnect(p):
    if p not in PLATFORMS:raise PublishError('Nền tảng không hợp lệ.')
    if AUTH.get(p)=='Đang chờ cấp quyền Google':raise PublishError('Chờ cấp quyền Google kết thúc.')
    import keyring
    if secret(p):keyring.delete_password('ChinaVideoStudio',p)
    with db() as c:
        c.execute('DELETE FROM channels WHERE platform=?',(p,))
        c.execute("UPDATE jobs SET state='cancelled',detail='Đã ngắt kết nối kênh' WHERE platform=? AND state='queued'",(p,))
    AUTH.pop(p,None)
    return {'message':'Đã xóa quyền lưu cục bộ và hủy lịch chờ. Thu hồi quyền tại nền tảng nếu cần.'}
def status():
    with db() as c:return {'installed':install_status(),'channels':[dict(r) for r in c.execute('SELECT * FROM channels')],'jobs':[dict(r) for r in c.execute('SELECT * FROM jobs ORDER BY due DESC LIMIT 100')],'auth':dict(AUTH)}
def queue(field,options):
    p=options.get('platform')
    if p not in PLATFORMS or options.get('consent') is not True:raise PublishError('Cần chọn kênh và xác nhận quyền đăng.')
    row=channel(p)
    if not row or row['id']!=options.get('channel'):raise PublishError('Chưa kết nối kênh hoặc kênh đã thay đổi.')
    title=str(options.get('title','')).strip();desc=str(options.get('description','')).strip()
    if desc.startswith('[MADE_FOR_KIDS]'):raise PublishError('Mô tả có tiền tố dành riêng.')
    if not title or len(title)>100 or len(desc)>4000:raise PublishError('Tiêu đề 1–100 ký tự, mô tả tối đa 4000 ký tự.')
    scheduled=options.get('when')
    now=time.time()
    at=datetime.fromisoformat(str(scheduled).replace('Z','+00:00')).timestamp() if scheduled else now
    if scheduled and at<now+30:raise PublishError('Lịch phải cách hiện tại tối thiểu 30 giây.')
    privacy=options.get('privacy','private')
    if privacy not in ('private','unlisted','public'):raise PublishError('Chế độ công khai không hợp lệ.')
    if p=='youtube' and options.get('audience') not in ('kids','general'):raise PublishError('Chọn đối tượng khán giả YouTube.')
    if p=='youtube' and options.get('audience')=='kids':desc='[MADE_FOR_KIDS]\n'+desc
    if p=='youtube' and scheduled and privacy!='public':raise PublishError('Lịch gốc YouTube cần chọn công khai tại thời điểm đã hẹn.')
    if not getattr(field,'file',None) or not str(field.filename).lower().endswith('.mp4'):raise PublishError('Chọn video MP4 đã xuất.')
    uid=uuid.uuid4().hex;path=ROOT/(uid+'.mp4')
    cap=64_000_000 if p=='tiktok' else 500_000_000
    try:
        with path.open('wb') as out:
            total=0
            while chunk:=field.file.read(1024*1024):
                total+=len(chunk)
                if total>cap:raise PublishError('Vượt giới hạn tệp của Studio: '+str(cap//1_000_000)+' MB.')
                out.write(chunk)
        result=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name','-of','csv=p=0',str(path)],capture_output=True,timeout=30)
        if result.returncode or result.stdout.strip()!=b'h264':raise PublishError('MP4 phải có video H.264; xuất lại bằng FFmpeg.')
        due=now if p=='youtube' else at
        with db() as c:c.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?)',(uid,p,row['id'],title,desc,due,at if scheduled else 0,privacy,'queued','Đã lưu lịch trên máy',int(options.get('synthetic') is True)))
    except Exception:
        path.unlink(missing_ok=True);raise
    return {'message':'Đã thêm vào hàng đợi','id':uid}
def cancel(uid):
    with db() as c:
        n=c.execute("UPDATE jobs SET state='cancelled',detail='Người dùng hủy' WHERE id=? AND state='queued'",(uid,)).rowcount
    if not n:raise PublishError('Chỉ hủy được lịch chưa bắt đầu tải.')
    (ROOT/(uid+'.mp4')).unlink(missing_ok=True)
    return {'message':'Đã hủy lịch cục bộ'}
def upload_url(url,platform):
    from urllib.parse import urlparse
    u=urlparse(url)
    valid=(u.hostname=='rupload.facebook.com' if platform=='facebook' else (u.hostname or '').endswith('.tiktokapis.com'))
    if u.scheme!='https' or not valid or u.username or u.password:raise PublishError('API trả URL tải lên không được hỗ trợ.')
    return url
def upload(j):
    p=j['platform'];path=ROOT/(j['id']+'.mp4');n=path.stat().st_size
    c=channel(p)
    if not c or c['id']!=j['channel']:raise PublishError('Kênh đã thay đổi, không gửi.')
    token=secret(p)
    if not token:raise PublishError('Chưa có quyền kênh.')
    if p=='youtube':
        from googleapiclient.http import MediaFileUpload
        client=youtube_client(token)
        items=client.channels().list(part='id',mine=True).execute().get('items',[])
        if not items or items[0]['id']!=j['channel']:raise PublishError('Kênh Google không còn khớp.')
        state={'privacyStatus':j['privacy'],'selfDeclaredMadeForKids':False}
        if j['publish_at']>time.time():
            state={'privacyStatus':'private','publishAt':datetime.fromtimestamp(j['publish_at'],timezone.utc).isoformat().replace('+00:00','Z')}
        elif j['publish_at']:raise PublishError('Đã quá giờ hẹn YouTube, hãy tạo lịch mới.')
        # User explicitly specifies audience in UI; don't guess.
        state['containsSyntheticMedia']=bool(j['synthetic'])
        state['selfDeclaredMadeForKids']=j['description'].startswith('[MADE_FOR_KIDS]\n')
        desc=j['description'].removeprefix('[MADE_FOR_KIDS]\n')
        result=client.videos().insert(part='snippet,status',body={'snippet':{'title':j['title'],'description':desc},'status':state},media_body=MediaFileUpload(str(path),mimetype='video/mp4',resumable=True)).execute(num_retries=0)
        if not result.get('id'):raise PublishError('YouTube không trả video ID.')
        return 'submitted','YouTube nhận video '+result['id']+' · kiểm tra trạng thái/lịch trong Studio'
    if p=='facebook':
        base='https://graph.facebook.com/v27.0/me/video_reels'
        hdr={'Authorization':'Bearer '+token}
        if call('GET','https://graph.facebook.com/v27.0/me',headers=hdr,params={'fields':'id'}).get('id')!=j['channel']:raise PublishError('Page không còn khớp token.')
        r=call('POST',base,headers=hdr,data={'upload_phase':'start'})
        vid=r.get('video_id')
        if not vid or not r.get('upload_url'):raise PublishError('Facebook chưa cấp phiên tải.')
        with path.open('rb') as f:call('POST',upload_url(r['upload_url'],p),headers={'Authorization':'OAuth '+token,'offset':'0','file_size':str(n),'Content-Type':'application/octet-stream'},data=f)
        r=call('POST',base,headers=hdr,data={'upload_phase':'finish','video_id':vid,'video_state':'PUBLISHED','title':j['title'],'description':j['description'],'is_ai_generated':str(bool(j['synthetic'])).lower()})
        if not r.get('success'):raise PublishError('Facebook chưa xác nhận nhận yêu cầu.')
        return 'submitted','Facebook nhận yêu cầu Reel '+str(vid)+' · chờ nền tảng xử lý'
    info=call('GET','https://open.tiktokapis.com/v2/user/info/',headers={'Authorization':'Bearer '+token},params={'fields':'open_id'})
    if info.get('data',{}).get('user',{}).get('open_id')!=j['channel']:raise PublishError('Kênh TikTok không còn khớp token.')
    r=call('POST','https://open.tiktokapis.com/v2/post/publish/inbox/video/init/',headers={'Authorization':'Bearer '+token},json={'source_info':{'source':'FILE_UPLOAD','video_size':n,'chunk_size':n,'total_chunk_count':1}})
    if r.get('error',{}).get('code')!='ok':raise PublishError('TikTok từ chối yêu cầu bản nháp; kiểm tra quyền video.upload.')
    meta=r['data']
    with path.open('rb') as f:call('PUT',upload_url(meta['upload_url'],p),headers={'Content-Type':'video/mp4','Content-Length':str(n),'Content-Range':f'bytes 0-{n-1}/{n}'},data=f)
    return 'submitted','TikTok nhận tệp bản nháp '+meta['publish_id']+' · mở hộp thư TikTok để hoàn tất; chưa đăng công khai.'
def worker_once():
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        j=c.execute("SELECT * FROM jobs WHERE state='queued' AND due<=? ORDER BY due LIMIT 1",(time.time(),)).fetchone()
        if not j:return
        c.execute("UPDATE jobs SET state='uploading',detail='Đang gửi API' WHERE id=?",(j['id'],))
    try:state,detail=upload(j)
    except PublishError as e:state,detail='needs_review',str(e)+' Không tự thử lại để tránh đăng trùng.'
    except Exception as e:state,detail='needs_review','API hoặc cấu hình chưa hoàn tất ('+type(e).__name__+'). Kiểm tra nền tảng, không tự thử lại.'
    with db() as c:c.execute('UPDATE jobs SET state=?,detail=? WHERE id=?',(state,detail,j['id']))
    if state=='submitted':(ROOT/(j['id']+'.mp4')).unlink(missing_ok=True)
def start_worker():
    with db() as c:c.execute("UPDATE jobs SET state='needs_review',detail='Máy chủ dừng khi đang gửi. Kiểm tra nền tảng trước khi thử lại.' WHERE state='uploading'")
    def loop():
        while True:
            try:worker_once()
            except Exception:pass
            time.sleep(5)
    threading.Thread(target=loop,daemon=True).start()

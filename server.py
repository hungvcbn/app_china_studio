"""Local-only HTTP server for China Video Studio; Python 3.11 recommended."""
import asyncio, cgi, importlib.util, json, math, os, shutil, subprocess, tempfile, urllib.request, webbrowser
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import publisher, chatgpt_studio
ROOT=Path(__file__).resolve().parent
PORT=8765
MODEL=None
def run(args,cwd=None):
    p=subprocess.run(args,cwd=cwd,capture_output=True,timeout=3600)
    if p.returncode: raise RuntimeError(p.stderr.decode('utf-8','replace')[-1000:])
    return p.stdout
def available(mod): return importlib.util.find_spec(mod) is not None
def tool(name):
    path=shutil.which(name)
    if not path: raise RuntimeError(f'Chưa cài {name} hoặc chưa thêm PATH.')
    return path
def copy_upload(field,path):
    if not getattr(field,'file',None): raise ValueError('Thiếu tệp đầu vào')
    with open(path,'wb') as out: shutil.copyfileobj(field.file,out)
def whisper(path):
    global MODEL
    from faster_whisper import WhisperModel
    if MODEL is None: MODEL=WhisperModel(os.getenv('WHISPER_MODEL','small'),device='cpu',compute_type='int8')
    segs,_=MODEL.transcribe(str(path),language='zh',vad_filter=True)
    return [{'start':s.start,'end':s.end,'text':s.text.strip()} for s in segs]
def translation(texts):
    import argostranslate.translate as tr
    import argostranslate.package as pkg
    def get():
        langs={l.code:l for l in tr.get_installed_languages()}
        if 'zh' in langs and 'vi' in langs:
            try: return langs['zh'].get_translation(langs['vi'])
            except Exception: pass
        return None
    translator=get()
    if translator is None:
        pkg.update_package_index()
        packages=pkg.get_available_packages()
        def install(a,b):
            p=next((p for p in packages if p.from_code==a and p.to_code==b),None)
            if not p: raise RuntimeError(f'Không có mô hình Argos {a} → {b}.')
            pkg.install_from_path(p.download())
        if any(p.from_code=='zh' and p.to_code=='vi' for p in packages): install('zh','vi')
        else: install('zh','en');install('en','vi')
        translator=get()
    if translator is None: raise RuntimeError('Không tìm thấy mô hình dịch Trung–Việt.')
    return [translator.translate(str(t)) if str(t).strip() else '' for t in texts]
def media_duration(path):
    value=run([tool('ffprobe'),'-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)]).decode().strip()
    duration=float(value)
    if not math.isfinite(duration) or duration<=0 or duration>600:
        raise ValueError('Chế độ tự động hỗ trợ video từ 1 giây đến 10 phút. Hãy chia video dài hơn.')
    return duration

def has_audio(path):
    return bool(run([tool('ffprobe'),'-v','error','-select_streams','a','-show_entries','stream=index','-of','csv=p=0',str(path)]).strip())

def visual_cues(path, duration, directory):
    import base64
    n=max(1,min(12,math.ceil(duration/4.5)))
    times=[(duration*i/n,duration*(i+1)/n) for i in range(n)]
    images=[]
    for i,(start,end) in enumerate(times):
        frame=directory/f'visual-{i}.jpg'
        run([tool('ffmpeg'),'-v','error','-y','-ss',str((start+end)/2),'-i',str(path),'-frames:v','1','-vf','scale=640:640:force_original_aspect_ratio=decrease',str(frame)])
        images.append(base64.b64encode(frame.read_bytes()).decode())
    prompt=(f'Bạn viết lời thuyết minh tiếng Việt cho video không có lời nói. Có {n} ảnh lần lượt theo thời gian, mỗi ảnh đại diện {duration/n:.1f} giây. '
            'Viết MỘT câu ngắn, tự nhiên cho mỗi ảnh, đúng điều nhìn thấy, không tự đặt thông số, giá, thương hiệu, kết quả hoặc thông tin không có trong ảnh. '
            'Nếu không rõ, mô tả trung tính. Trả JSON duy nhất {"lines":["câu 1", "câu 2"]}, đủ số ảnh, không có lời giải thích.')
    payload={'model':os.getenv('OLLAMA_VISION_MODEL','qwen2.5vl:3b'),'messages':[{'role':'user','content':prompt,'images':images}],'format':'json','stream':False,'options':{'temperature':0.2}}
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',json.dumps(payload).encode(),{'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=600) as r: content=json.load(r)['message']['content']
        lines=json.loads(content)['lines']
        if len(lines)!=n or not all(isinstance(line,str) and line.strip() for line in lines):
            raise RuntimeError('Mô hình trả về lời dẫn không đúng số cảnh.')
    except Exception as e:
        raise RuntimeError('Không tạo được lời dẫn từ hình ảnh. Mở Ollama và chạy ollama pull qwen2.5vl:3b, hoặc nhập lời dẫn/phụ đề Việt thủ công. Chi tiết: '+str(e)) from e
    return [{'start':round(start,3),'end':round(end,3),'text':line.strip()} for (start,end),line in zip(times,lines)]

def automatic_cues(path, directory, mode):
    duration=media_duration(path)
    if mode not in ['auto','speech','visual']: raise ValueError('Chế độ lồng tiếng không hợp lệ.')
    if mode!='visual' and has_audio(path):
        if not available('faster_whisper'): raise RuntimeError('Chưa cài Faster-Whisper. Chạy INSTALL-AI.bat hoặc chọn chế độ video không lời nếu biết chắc không có giọng.')
        recognized=whisper(path)
        recognized=[c for c in recognized if c['text'].strip() and c['end']>c['start']]
        if recognized:
            if not available('argostranslate'): raise RuntimeError('Chưa cài Argos Translate. Chạy INSTALL-AI.bat.')
            translated=translation([c['text'] for c in recognized])
            for c,t in zip(recognized,translated): c['original']=c['text'];c['text']=str(t).strip()
            return {'mode':'speech','duration':duration,'cues':recognized}
    if mode=='speech': raise RuntimeError('Không phát hiện lời nói tiếng Trung rõ ràng. Thử chế độ video không lời.')
    return {'mode':'visual','duration':duration,'cues':visual_cues(path,duration,directory)}

def timed_voice(cues, duration, voice, directory):
    import edge_tts
    duration=float(duration)
    if not math.isfinite(duration) or not 0<duration<=600: raise ValueError('Thời lượng hợp lệ: tối đa 10 phút.')
    if voice not in ['vi-VN-HoaiMyNeural','vi-VN-NamMinhNeural']: raise ValueError('Giọng đọc không hợp lệ.')
    if not isinstance(cues,list) or not 1<=len(cues)<=150: raise ValueError('Cần từ 1 tới 150 câu phụ đề.')
    rows=[]
    for cue in cues:
        start,end=float(cue['start']),float(cue['end'])
        text=str(cue['text']).strip()
        if not math.isfinite(start) or not math.isfinite(end): raise ValueError('Mốc thời gian không hợp lệ.')
        if text and 0<=start<end<=duration+.1:
            if len(text)>500: raise ValueError('Mỗi câu tối đa 500 ký tự.')
            rows.append((start,min(duration,end),text))
    rows.sort()
    if not rows: raise ValueError('Không có câu phụ đề hợp lệ.')
    # Clamp overlapping cues to the next start; never overlay two voices.
    rows=[(start,min(end,rows[i+1][0]) if i+1<len(rows) else end,text) for i,(start,end,text) in enumerate(rows)]
    rows=[r for r in rows if r[1]-r[0]>=.15]
    if not rows: raise ValueError('Các mốc phụ đề trùng nhau hoặc quá ngắn.')
    async def generate():
        sem=asyncio.Semaphore(3)
        async def one(i,text):
            async with sem:
                await edge_tts.Communicate(text,voice).save(str(directory/f'voice-{i}.mp3'))
        await asyncio.gather(*(one(i,t) for i,(_,__,t) in enumerate(rows)))
    asyncio.run(generate())
    sample_rate=24000
    pcm=bytearray(math.ceil(duration*sample_rate)*2)
    for i,(start,end,_) in enumerate(rows):
        p=directory/f'voice-{i}.mp3'
        actual=media_duration(p);span=end-start
        rate=max(1,actual/max(.1,span-.05))
        if rate>4: raise ValueError(f'Câu {i+1} quá dài so với mốc thời gian, hãy rút gọn.')
        factors=[]
        while rate>2: factors.append('atempo=2');rate/=2
        if rate>1.001:factors.append(f'atempo={rate:.6f}')
        filters=','.join(factors+['loudnorm=I=-17:TP=-2:LRA=7','apad',f'atrim=duration={span:.6f}'])
        raw=run([tool('ffmpeg'),'-v','error','-i',str(p),'-af',filters,'-ar',str(sample_rate),'-ac','1','-f','s16le','pipe:1'])
        offset=round(start*sample_rate)*2; count=min(len(raw),round(span*sample_rate)*2,len(pcm)-offset)
        if count>0: pcm[offset:offset+count]=raw[:count]
    raw_path=directory/'timeline.pcm';raw_path.write_bytes(pcm)
    out=directory/'timed-dub.mp3'
    run([tool('ffmpeg'),'-v','error','-y','-f','s16le','-ar',str(sample_rate),'-ac','1','-i',str(raw_path),'-c:a','libmp3lame','-b:a','96k',str(out)])
    return out

def render(directory,opts,has_dub):
    start=float(opts.get('start',0)); end=opts.get('end'); volume=float(opts.get('volume',1))
    if not all(math.isfinite(n) for n in [start,volume]) or start<0 or not 0<=volume<=1: raise ValueError('Tham số không hợp lệ.')
    if end is not None and (not math.isfinite(float(end)) or float(end)<=start): raise ValueError('Khoảng cắt không hợp lệ.')
    args=[tool('ffmpeg'),'-hide_banner','-y','-ss',str(start),'-i','input.video']
    if has_dub:
        if opts.get('dubTimeline') and start>0: args+=['-ss',str(start)]
        args+=['-i','dub.audio']
    if end is not None: args+=['-t',str(float(end)-start)]
    ratio=opts.get('ratio','original')
    sizes={'9:16':(720,1280),'16:9':(1280,720),'1:1':(720,720)}
    if ratio not in ['original',*sizes]: raise ValueError('Tỷ lệ không hợp lệ.')
    vf='scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1'
    if ratio in sizes:
        w,h=sizes[ratio];vf=f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1'
    if str(opts.get('srt','')).strip():
        (directory/'captions.srt').write_text(opts['srt'],encoding='utf-8')
        vf+=",subtitles=captions.srt:force_style='FontName=Arial,FontSize=20,Outline=2,Alignment=2,MarginV=24'"
    probe=run([tool('ffprobe'),'-v','error','-select_streams','a','-show_entries','stream=index','-of','csv=p=0','input.video'],directory)
    audio=bool(probe.strip())
    if has_dub:
        if audio:
            args+=['-filter_complex',f'[0:a]volume={volume},apad[orig];[1:a]apad[dub];[orig][dub]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.98[a]','-map','0:v:0','-map','[a]']
        else: args+=['-map','0:v:0','-map','1:a:0','-af','apad']
        args+=['-shortest']
    else:
        args+=['-map','0:v:0','-map','0:a:0?']
        if audio: args+=['-af',f'volume={volume}']
    args+=['-vf',vf,'-c:v','libx264','-preset','fast','-crf','22','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart','output.mp4']
    run(args,directory)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'dist'),**kw)
    def respond(self,data,status=200,typ='application/json'):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def send_path(self,path,typ):
        self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(path.stat().st_size));self.end_headers()
        with path.open('rb') as f: shutil.copyfileobj(f,self.wfile)
    def do_GET(self):
        if self.path=='/api/publish-status':
            if self.headers.get('Host') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}'):return self.respond(b'Forbidden',403,'text/plain')
            self.respond(publisher.status())
        elif self.path=='/api/health':
            self.respond({'ffmpeg':bool(shutil.which('ffmpeg') and shutil.which('ffprobe')),'whisper':available('faster_whisper'),'argos':available('argostranslate'),'ocr':bool(shutil.which('tesseract')),'tts':available('edge_tts')})
        else: super().do_GET()
    def do_POST(self):
        # Only accept same-origin browser requests, bound to loopback.
        if self.headers.get('Host') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}') or self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}'):
            self.respond(b'Only same-origin local requests are accepted.',403,'text/plain');return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>2*1024**3: raise ValueError('Tệp quá lớn hoặc thiếu dữ liệu (giới hạn 2 GB).')
            action=self.path.split('/')[-1]
            if action in ['transcribe','ocr','render','auto-cues','publish-queue']:
                if not self.headers.get('Content-Type','').startswith('multipart/form-data'): raise ValueError('Thiếu multipart.')
                fields=cgi.FieldStorage(fp=self.rfile,headers=self.headers,environ={'REQUEST_METHOD':'POST','CONTENT_TYPE':self.headers['Content-Type'],'CONTENT_LENGTH':str(length)})
                if action=='publish-queue':
                    self.respond(publisher.queue(fields['video'],json.loads(fields.getfirst('options','{}'))));return
                with tempfile.TemporaryDirectory(prefix='studio_') as folder:
                    d=Path(folder)
                    if action=='ocr':
                        copy_upload(fields['image'],d/'frame.png')
                        out=run([tool('tesseract'),str(d/'frame.png'),'stdout','-l','chi_sim'])
                        self.respond({'text':out.decode('utf-8','replace')})
                    else:
                        copy_upload(fields['video'],d/'input.video')
                        if action=='transcribe': self.respond({'cues':whisper(d/'input.video')})
                        elif action=='auto-cues': self.respond(automatic_cues(d/'input.video',d,fields.getfirst('mode','auto')))
                        else:
                            has_dub='dub' in fields
                            if has_dub: copy_upload(fields['dub'],d/'dub.audio')
                            render(d,json.loads(fields.getfirst('options','{}')),has_dub)
                            self.send_path(d/'output.mp4','video/mp4')
            else:
                if length>2_000_000: raise ValueError('Văn bản quá dài.')
                data=json.loads(self.rfile.read(length))
                if action=='chatgpt-status': self.respond(chatgpt_studio.status())
                elif action=='chatgpt-login': self.respond(chatgpt_studio.start_login(data.get('account')))
                elif action=='chatgpt-select': self.respond(chatgpt_studio.select_profile(data.get('account')))
                elif action=='chatgpt-disconnect': self.respond(chatgpt_studio.disconnect(data.get('account')))
                elif action=='chatgpt-models': self.respond(chatgpt_studio.models(data.get('account')))
                elif action=='chatgpt-generate': self.respond(chatgpt_studio.generate(data))
                elif action=='publish-connect': self.respond(publisher.connect(data))
                elif action=='publish-disconnect': self.respond(publisher.disconnect(data.get('platform')))
                elif action=='publish-cancel': self.respond(publisher.cancel(data.get('id')))
                elif action=='translate': self.respond({'texts':translation(data['texts'])})
                elif action=='dub-cues':
                    with tempfile.TemporaryDirectory() as folder:
                        p=timed_voice(data['cues'],data['duration'],data['voice'],Path(folder))
                        self.send_path(p,'audio/mpeg')
                elif action=='tts':
                    import edge_tts
                    voice=data.get('voice','vi-VN-HoaiMyNeural')
                    if voice not in ['vi-VN-HoaiMyNeural','vi-VN-NamMinhNeural']: raise ValueError('Giọng không hợp lệ.')
                    with tempfile.TemporaryDirectory() as folder:
                        p=Path(folder)/'voice.mp3'
                        asyncio.run(edge_tts.Communicate(data['text'],voice).save(str(p)))
                        self.send_path(p,'audio/mpeg')
                elif action=='ollama':
                    mode=data.get('kind')
                    prompt=('Rà soát văn bản được cung cấp dựa trên các nhóm rủi ro bản quyền, quyền riêng tư, lừa đảo, bạo lực, quấy rối và nội dung nhạy cảm. Nêu phần cần sửa để tuân thủ, không hướng dẫn né kiểm duyệt, không cam kết duyệt.' if mode=='review' else 'Viết tiêu đề, mô tả trung thực và 5 hashtag tiếng Việt dựa trên nội dung được cung cấp. Không bịa đặt thông tin.')
                    req=urllib.request.Request('http://127.0.0.1:11434/api/generate',json.dumps({'model':os.environ.get('OLLAMA_MODEL','qwen2.5:3b'),'prompt':prompt+'\nNền tảng: '+data['platform']+'\nNội dung:\n'+data['text'],'stream':False}).encode(),{'Content-Type':'application/json'})
                    with urllib.request.urlopen(req,timeout=600) as res:self.respond({'text':json.load(res)['response']})
                else:self.respond(b'Unknown endpoint',404,'text/plain')
        except Exception as e:
            if self.path.startswith('/api/chatgpt-'):
                message=str(e) if isinstance(e,chatgpt_studio.StudioError) else 'Không hoàn tất tác vụ ('+type(e).__name__+'). Kiểm tra cài đặt và quyền.'
                self.respond(message.encode('utf-8'),400,'text/plain; charset=utf-8');return
            if self.path.startswith('/api/publish-') and not isinstance(e,(publisher.PublishError,ValueError)):
                self.respond(('Không hoàn tất tác vụ: '+type(e).__name__+'; kiểm tra cấu hình API.').encode(),400,'text/plain; charset=utf-8');return
            self.respond(str(e).encode('utf-8','replace'),400,'text/plain; charset=utf-8')
if __name__=='__main__':
    url=f'http://127.0.0.1:{PORT}'
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    print('China Video Studio:',url,flush=True)
    if os.getenv('STUDIO_NO_BROWSER')!='1':webbrowser.open(url)
    publisher.start_worker()
    server.serve_forever()

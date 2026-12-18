import os,secrets,sqlite3
from pathlib import Path
from flask import Flask,request,render_template,send_from_directory,abort,redirect
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=1024**3
root=Path(__file__).resolve().parent
data=root/'dados'
data.mkdir(exist_ok=True)
key=data/'senha.txt'
if not key.exists():
    key.write_text(secrets.token_urlsafe(16))
    key.chmod(0o600)
password=os.getenv('SENHA') or key.read_text().strip()
def db():
    c=sqlite3.connect(data/'portfolio.db')
    c.row_factory=sqlite3.Row
    return c
with db() as c:
    c.execute('create table if not exists films(id text,title text,category text,credit text)')
    c.execute('create table if not exists featured(slot text primary key, film text)')
    c.execute("update films set category='1' where category not in ('1','2','3','4','5')")
    c.execute('create table if not exists profile(name text,email text)')
@app.after_request
def headers(r):
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['X-Frame-Options']='DENY'
    return r
@app.get('/portfolio-media/<name>')
def portfolio_media(name):
    return send_from_directory(root/'docs'/'media',name)

@app.get('/media/<path:name>')
def media(name):
    if name=="logo.png": return send_from_directory(data,name)
    if not name.endswith(('.mp4','.jpg')): abort(404)
    return send_from_directory(data,name)
@app.route('/admin',methods=['GET','POST'])
@app.get('/')
def home():
    admin=request.path=='/admin'
    if admin:
        auth=request.authorization
        if not auth or auth.username!='admin' or not secrets.compare_digest((auth.password or '').encode(),password.encode()):
            return 'Acesso restrito',401,{'WWW-Authenticate':'Basic realm="Portfolio"'}
    with db() as c:
        if request.method=='POST':
            if request.headers.get('X-Portfolio')!='1': abort(403)
            f=request.form
            if 'logo' in request.files:
                logo=request.files['logo']
                if logo.read(8)!=bytes.fromhex('89504e470d0a1a0a'): return 'Use uma logo PNG.',400
                logo.seek(0)
                logo.save(data/'logo.png')
            elif 'name' in f:
                c.execute('delete from profile')
                c.execute('insert into profile values (?,?)',(f['name'],f['email']))
            elif 'feature' in f:
                c.execute('insert or replace into featured select category,id from films where id=?',(f['feature'],))
            elif 'delete' in f:
                i=f['delete']
                if c.execute('delete from films where id=?',(i,)).rowcount:
                    for ext in ['.mp4','.jpg']: (data/(i+ext)).unlink(missing_ok=True)
            else:
                if f['category'] not in ['1','2','3','4','5']: abort(400)
                v=request.files['video']
                p=request.files['poster']
                if v.read(8)[4:]!=b'ftyp' or p.read(3)!=b'\xff\xd8\xff': return 'Use MP4 e capa JPEG.',400
                i=secrets.token_hex(12)
                for file,ext in [(v,'.mp4'),(p,'.jpg')]:
                    file.seek(0)
                    file.save(data/(i+ext))
                c.execute('insert into films values (?,?,?,?)',(i,f['title'],f['category'],f['credit']))
                if 'primary' in f:
                    c.execute('insert or replace into featured values (?,?)',(f['category'],i))
            return '',204
        films=[dict(r) for r in c.execute('select films.* from films left join featured on slot=category order by category, (film=id) desc, films.rowid')]
        profile=c.execute('select * from profile').fetchone() or dict(name='EVERTON.MOV',email='')
    return render_template('index.html',admin=admin,films=films,profile=profile,logo=(data/"logo.png").exists())
if __name__=='__main__':
    from waitress import serve
    serve(app,host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8000')),max_request_body_size=1024**3)

import re,os,subprocess,urllib.request,concurrent.futures as cf
src=open('java/io/luma/android/Panel.java').read()
cat=re.search(r'CATALOG="(.*?)";',src).group(1).replace('\\n','\n')
apps=[a.split(':') for l in cat.split('\n') for a in l.split('|')[1].split(',')]
out='assets/icons/store'; os.makedirs(out,exist_ok=True)
def get(u):
    try: return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read()
    except Exception: return None
def one(a):
    title,pkg,slug=a; dst=f'{out}/{slug}.png'
    if os.path.exists(dst): return None
    tail=slug.split('.')[-1].lower()
    urls=[]
    if '.' in slug: urls.append(f'https://dl.flathub.org/repo/appstream/x86_64/icons/128x128/{slug}.png')
    for n in dict.fromkeys([slug,tail,pkg,'google-'+tail]):
        urls.append(f'https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/{n}.png')
    for u in urls:
        d=get(u)
        if d and d[:4]==b'\x89PNG':
            open(dst,'wb').write(d)
            subprocess.run(['convert',dst,'-resize','128x128',dst],stderr=subprocess.DEVNULL); return None
    for n in dict.fromkeys([tail,slug,pkg,pkg.split('-')[0]]):
        d=get(f'https://raw.githubusercontent.com/PapirusDevelopmentTeam/papirus-icon-theme/master/Papirus/64x64/apps/{n}.svg')
        if d and len(d)<100 and d.strip().endswith(b'.svg'): d=get('https://raw.githubusercontent.com/PapirusDevelopmentTeam/papirus-icon-theme/master/Papirus/64x64/apps/'+d.strip().decode())
        if d and b'<svg' in d:
            subprocess.run(['rsvg-convert','-w','128','-h','128','-o',dst],input=d); return None
    return title
miss=[m for m in cf.ThreadPoolExecutor(12).map(one,apps) if m]
print(len(apps),'apps; missing',len(miss),miss)

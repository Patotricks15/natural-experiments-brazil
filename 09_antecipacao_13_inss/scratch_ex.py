import requests,re,html,sys
H={"User-Agent":"Mozilla/5.0"}
for u in sys.stdin.read().split():
    try:
        h=requests.get(u,headers=H,timeout=40).text
    except Exception as e: print('##',u,'ERR',e); continue
    t=re.search(r'<h1[^>]*>(.*?)</h1>',h,re.S); t=re.sub('<[^>]+>','',t.group(1)).strip() if t else ''
    d=re.search(r'Publicado em ([\d/]+)',h)
    body=re.findall(r'<p[^>]*>(.*?)</p>',h,re.S)
    body=' '.join(html.unescape(re.sub('<[^>]+>','',b)).strip() for b in body)
    body=re.sub(r'\s+',' ',body)[:int(sys.argv[1]) if len(sys.argv)>1 else 1100]
    print('##',u.split('/noticia/')[-1],'|',d.group(1) if d else '','|',t,'\n',body,'\n')

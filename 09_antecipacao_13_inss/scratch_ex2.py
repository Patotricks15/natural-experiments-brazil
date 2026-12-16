import requests,re,html,sys,json
H={"User-Agent":"Mozilla/5.0"}
n=int(sys.argv[1])
for u in sys.stdin.read().split():
    h=requests.get(u,headers=H,timeout=40).text
    m=re.search(r'\{"body":\{"site":"agenciabrasil".*?"text":"(.*?)"[,}]',h,re.S)
    if m:
        try: t=json.loads('"'+m.group(1)+'"')
        except Exception: t=m.group(1)
    else:
        t=' '.join(html.unescape(re.sub('<[^>]+>','',b)) for b in re.findall(r'<p[^>]*>(.*?)</p>',h,re.S))
    print('##',u.split('/noticia/')[-1][:60],'\n',re.sub(r'\s+',' ',t)[:n],'\n')

import sys,requests,re,html,json
H={"User-Agent":"Mozilla/5.0"}
def resolve(link):
    tok=link.split('/articles/')[1].split('?')[0]
    for base in ("https://news.google.com/articles/","https://news.google.com/rss/articles/"):
        p=requests.get(base+tok,headers=H,timeout=30).text
        sg=re.search(r'data-n-a-sg="([^"]+)"',p); ts=re.search(r'data-n-a-ts="([^"]+)"',p)
        if sg and ts: break
    else: return '?nosig'
    payload=["Fbv4je",json.dumps(["garturlreq",[["X","X",["X","X"],None,None,1,1,"US:en",None,1,None,None,None,None,None,0,1],"X","X",1,[1,1,1],1,1,None,0,0,None,0],tok,int(ts.group(1)),sg.group(1)]),None,"generic"]
    r=requests.post("https://news.google.com/_/DotsSplashUi/data/batchexecute",headers={**H,"Content-Type":"application/x-www-form-urlencoded;charset=UTF-8"},data="f.req="+requests.utils.quote(json.dumps([[payload]])),timeout=30)
    m=re.search(r'\\"(https?://[^\\"]+)\\"',r.text)
    return m.group(1) if m else '?nomatch'
q=sys.argv[1]
r=requests.get("https://news.google.com/rss/search",params={"q":q,"hl":"pt-BR","gl":"BR","ceid":"BR:pt-419"},headers=H,timeout=40)
for it in re.findall(r'<item>(.*?)</item>',r.text,re.S)[:int(sys.argv[2]) if len(sys.argv)>2 else 8]:
    t=re.search(r'<title>(.*?)</title>',it,re.S).group(1); p=re.search(r'<pubDate>(.*?)</pubDate>',it).group(1)
    l=re.search(r'<link>(.*?)</link>',it).group(1)
    print(p[5:16],'|',html.unescape(t)[:90],'|',resolve(l))

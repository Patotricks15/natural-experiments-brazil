import sys,re,html,requests
sys.argv=[sys.argv[0],'x']
exec(open('scratch_gnews.py').read().split("q=sys.argv[1]")[0])
import itertools
GOV=re.compile(r'(gov\.br|agenciabrasil|agenciagov|in\.gov\.br|inss\.gov|previdencia\.gov|camara\.leg|senado\.leg)')
def run(q,n=15):
    r=requests.get("https://news.google.com/rss/search",params={"q":q,"hl":"pt-BR","gl":"BR","ceid":"BR:pt-419"},headers=H,timeout=40)
    out=[]
    for it in re.findall(r'<item>(.*?)</item>',r.text,re.S)[:n]:
        src=re.search(r'<source url="(.*?)"',it); 
        if not (src and GOV.search(src.group(1))): continue
        t=re.search(r'<title>(.*?)</title>',it,re.S).group(1); p=re.search(r'<pubDate>(.*?)</pubDate>',it).group(1)
        l=re.search(r'<link>(.*?)</link>',it).group(1)
        out.append((p[5:16],html.unescape(t)[:95],resolve(l)))
    return out
seen=set()
import json
for spec in sys.stdin.read().strip().splitlines():
    y,after,before,*qs=spec.split('|')
    for q in qs:
        try:
            for a in run(f"{q} after:{after} before:{before}"):
                if a[2] in seen: continue
                seen.add(a[2]); print(y,'|',*a,sep=' | ')
        except Exception as e: print('ERR',e)

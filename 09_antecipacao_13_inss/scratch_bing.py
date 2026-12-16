import html,sys,re,base64,urllib.parse,requests
q=sys.argv[1]
h=requests.get("https://www.bing.com/search",params={"q":q,"count":15,"setlang":"pt-BR","cc":"BR","mkt":"pt-BR"},headers={"User-Agent":"Mozilla/5.0","Accept-Language":"pt-BR"},timeout=40).text
for m in re.finditer(r'<li class="b_algo".*?</li>',h,re.S):
    b=m.group(0)
    u=re.search(r'href="([^"]+)"',b).group(1)
    u=html.unescape(u); mm=re.search(r'[?&]u=a1([^&"]+)',u)
    if mm:
        s=mm.group(1); s+="="*(-len(s)%4); u=base64.urlsafe_b64decode(s).decode()
    t=re.sub(r'<[^>]+>','',re.search(r'<h2.*?</h2>',b,re.S).group(0))
    d=re.sub(r'<[^>]+>','',b.split('</h2>')[-1])[:220]
    import html; t=html.unescape(t); d=html.unescape(d); print(t[:90],'|',u,'|',d.strip()[:200]); 

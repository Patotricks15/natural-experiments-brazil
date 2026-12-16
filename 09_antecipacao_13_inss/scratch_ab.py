import requests,re,html,sys
H={"User-Agent":"Mozilla/5.0"}
seen={}
for tag in ["decimo-terceiro-salario","aposentados-do-inss","13o-salario"]:
  for pg in range(0,60):
    try: r=requests.get(f"https://agenciabrasil.ebc.com.br/tags/{tag}",params={"page":pg},headers=H,timeout=30)
    except Exception as e: print('ERR',tag,pg,e); break
    if r.status_code!=200: print(tag,pg,r.status_code); break
    links=re.findall(r'href="(/[a-z\-/]*?/noticia/(\d{4})-(\d{2})/[^"]+)"',r.text)
    if not links: break
    for u,y,m in links: seen[u]=(y,m)
    if min(int(y) for _,y,_ in links)<2015: break
for u,(y,m) in sorted(seen.items(), key=lambda x:x[1]):
    if re.search(r'inss|aposent|pension|previd|abono|13|decimo',u) and int(y)<=2025: print(y,m,'https://agenciabrasil.ebc.com.br'+u)

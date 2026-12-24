"""Replace one named layout: sub.py world 'Name' < new block (starting with '== Name')"""
import re,sys
f,name=sys.argv[1],sys.argv[2];p=f'{sys.path[0]}/levels/{f}.txt'
b=re.split(r'(?m)^(?=== )',open(p).read())
hit=[i for i,x in enumerate(b) if x.startswith('== '+name)]
assert len(hit)==1,(name,hit)
b[hit[0]]=sys.stdin.read().strip('\n')+'\n';open(p,'w').write(''.join(b))

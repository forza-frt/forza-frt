// ONE BLOCK level forge: offline companion for hand-drawn layouts (tools/levels/*.txt).
//   g++ -O2 -std=c++17 -pthread level_forge.cpp -o forge && ./forge in.txt outdir world firstId [onlyId]
// For each layout it either solves the fixed start ('@' + capital letters in the map), or explores the
// COMPLETE state space of the layout and picks the start position whose optimal solution scores best
// inside the requested length band. It is a second, independent implementation of the rules:
// tests/ re-solve every level with the in-game GDScript solver and compare the results.
#include <bits/stdc++.h>
#include <atomic>
#include <thread>
using namespace std;
typedef uint32_t u32;
struct Def{int id;string name,tip;int lo=0,hi=0,stones=0,seed=1;vector<string> map;};
static const char* COL[6]={"blue","green","yellow","red","purple","stone"};
static const string TG="bgyrp",BL="BGYRPS";
static const int DX[4]={0,1,0,-1},DY[4]={-1,0,1,0};
struct Sw{int c,g;bool latch;int bit;};
struct L{
  Def d;int w,h,n=0;vector<int> cx,cy,nb,ice,portal,tgt,door,sw;vector<Sw> sws;vector<int> col;int player=-1;vector<int> start;
  int latchBits=0;set<string> mech;string err;
  int idx[16][16];
  // step outputs
  int ob,obc,ol,op;bool usedPortal,usedDoor;int slid;
  int ntargets=0;
  bool parse(const Def&def){
    d=def;h=d.map.size();w=0;for(auto&r:d.map)w=max(w,(int)r.size());for(auto&r:d.map)r.resize(w,' ');
    if(w>10||h>11){err="too big";return false;}
    memset(idx,-1,sizeof idx);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){char c=d.map[y][x];if(c!='#'&&c!=' '){idx[y][x]=n++;cx.push_back(x);cy.push_back(y);
      if(!x||!y||x==w-1||y==h-1){err="open border";return false;}}}
    nb.assign(n*4,-1);ice.assign(n,0);portal.assign(n,-1);tgt.assign(n,-1);door.assign(n,-1);sw.assign(n,-1);
    map<char,int> pp;vector<pair<int,int>> bl;vector<int> tc;
    for(int c=0;c<n;c++){char ch=d.map[cy[c]][cx[c]];
      for(int k=0;k<4;k++){int nx=cx[c]+DX[k],ny=cy[c]+DY[k];nb[c*4+k]=idx[ny][nx];if(d.map[ny][nx]==' '){err="leaks to void";return false;}}
      size_t q;
      if(ch=='~'){ice[c]=1;mech.insert("ice");}
      else if((q=TG.find(ch))!=string::npos){tgt[c]=q;tc.push_back(q);}
      else if(ch>='1'&&ch<='4'){mech.insert("portal");if(pp.count(ch)){portal[c]=pp[ch];portal[pp[ch]]=c;pp.erase(ch);}else pp[ch]=c;}
      else if(ch=='q'||ch=='w'){sw[c]=sws.size();sws.push_back({c,ch=='q'?0:1,false,0});mech.insert("switch");}
      else if(ch=='k'||ch=='m'){sw[c]=sws.size();sws.push_back({c,ch=='k'?2:3,true,1<<latchBits++});mech.insert("switch");}
      else if(ch=='Q')door[c]=0;else if(ch=='W')door[c]=1;else if(ch=='K')door[c]=2;else if(ch=='M')door[c]=3;
      else if((q=BL.find(ch))!=string::npos)bl.push_back({(int)q,c});
      else if(ch=='@')player=c; else if(ch!='.'){err=string("bad char ")+ch;return false;}
      if(door[c]>=0)mech.insert("door");
    }
    if(pp.size()){err="unpaired portal";return false;}
    ntargets=tc.size();
    if(player>=0){sort(bl.begin(),bl.end());for(auto&b:bl){col.push_back(b.first);start.push_back(b.second);}}
    else{sort(tc.begin(),tc.end());col=tc;for(int i=0;i<d.stones;i++)col.push_back(5);}
    vector<int> cc;for(int c:col)if(c<5)cc.push_back(c);sort(tc.begin(),tc.end());if(cc!=tc){err="blocks/targets mismatch";return false;}
    return true;
  }
  int at(const int*b,int c){for(size_t i=0;i<col.size();i++)if(b[i]==c)return i;return -1;}
  bool open(int g,int p,const int*b,int l){for(auto&s:sws)if(s.g==g){if(s.latch){if(!(l&s.bit))return false;}else if(s.c!=p&&at(b,s.c)<0)return false;}return true;}
  bool closed(int c,int p,const int*b,int l){return door[c]>=0&&!open(door[c],p,b,l);}
  int slide(int c,int k,int avoid,int p,const int*b0,const int*b,int l){
    while(ice[c]){int m=nb[c*4+k];if(m<0||m==avoid||at(b,m)>=0||closed(m,p,b0,l))break;
      if(portal[m]>=0){int q=portal[m];if(q==avoid||at(b,q)>=0)break;usedPortal=true;return q;}
      if(door[m]>=0)usedDoor=true;c=m;slid++;}
    return c;}
  bool step(int p,const int*b,int l,int k){
    usedPortal=usedDoor=false;slid=0;int m=nb[p*4+k];if(m<0)return false;int i=at(b,m);
    if(i<0&&closed(m,p,b,l))return false;
    if(door[m]>=0)usedDoor=true;
    int dest=m;bool warp=false;if(i<0&&portal[m]>=0){dest=portal[m];warp=true;i=at(b,dest);usedPortal=true;}
    ob=i;obc=-1;int nbk[8];memcpy(nbk,b,sizeof(int)*col.size());
    if(i>=0){int t=nb[dest*4+k];if(t<0||t==p||at(b,t)>=0||closed(t,p,b,l))return false;
      if(door[t]>=0)usedDoor=true;
      if(portal[t]>=0){int q=portal[t];if(q==p||at(b,q)>=0)return false;t=q;usedPortal=true;}
      else t=slide(t,k,p,p,b,b,l);
      obc=t;nbk[i]=t;}
    if(!warp)dest=slide(dest,k,-1,p,b,nbk,l);
    op=dest;ol=l;auto tl=[&](int c){if(sw[c]>=0&&sws[sw[c]].latch)ol|=sws[sw[c]].bit;};tl(dest);if(i>=0)tl(obc);
    return true;}
  bool solved(const int*b){int m=0;for(size_t i=0;i<col.size();i++)if(col[i]<5&&tgt[b[i]]==col[i])m++;return m==ntargets;}
  // --- state indexing: canonical (equal colours sorted)
  size_t total(){size_t t=(size_t)1<<latchBits;for(size_t i=0;i<=col.size();i++)t*=n;return t;}
  u32 enc(int p,const int*b0,int l){int b[8];int k=col.size();memcpy(b,b0,k*sizeof(int));
    for(int i=0;i<k;){int j=i+1;while(j<k&&col[j]==col[i])j++;sort(b+i,b+j);i=j;}
    size_t v=l;v=v*n+p;for(int i=0;i<k;i++)v=v*n+b[i];return v;}
  bool dec(size_t v,int&p,int*b,int&l){int k=col.size();for(int i=k-1;i>=0;i--){b[i]=v%n;v/=n;}p=v%n;l=v/n;
    for(int i=0;i<k;i++){if(b[i]==p)return false;for(int j=0;j<i;j++)if(b[i]==b[j])return false;if(i&&col[i]==col[i-1]&&b[i]<b[i-1])return false;}return true;}
  vector<uint16_t> dist;
  void explore(){
    size_t T=total();vector<u32> head(T+1,0);int p,b[8],l,nbk[8];int k=col.size();
    auto each=[&](size_t s,auto f){if(!dec(s,p,b,l)||solved(b))return;for(int q=0;q<4;q++)if(step(p,b,l,q)){memcpy(nbk,b,sizeof(int)*k);if(ob>=0)nbk[ob]=obc;f(enc(op,nbk,ol));}};
    for(size_t s=0;s<T;s++)each(s,[&](u32 t){head[t+1]++;});
    for(size_t s=0;s<T;s++)head[s+1]+=head[s];
    vector<u32> edge(head[T]);{vector<u32> pos(head.begin(),head.end()-1);for(size_t s=0;s<T;s++)each(s,[&](u32 t){edge[pos[t]++]=s;});}
    dist.assign(T,65535);vector<u32> q;for(size_t s=0;s<T;s++)if(dec(s,p,b,l)&&solved(b)){dist[s]=0;q.push_back(s);}
    for(size_t i=0;i<q.size();i++){u32 s=q[i];for(u32 e=head[s];e<head[s+1];e++)if(dist[edge[e]]==65535){dist[edge[e]]=dist[s]+1;q.push_back(edge[e]);}}
  }
  struct M{string sol;int pushes=0,changes=0,portals=0,doors=0,slides=0,turns=0,walk=0;double score=0;};
  M trace(int p,vector<int> b,int l){M m;int last=-1,lk=-1;set<int> moved;
    while(!solved(b.data())){int cur=dist[enc(p,b.data(),l)];int bk=-1,bs=-1;
      for(int k=0;k<4;k++)if(step(p,b.data(),l,k)){auto c=b;if(ob>=0)c[ob]=obc;if(dist[enc(op,c.data(),ol)]==cur-1){int s=(ob>=0&&ob==last?2:0)+(k==lk);if(s>bs)bs=s,bk=k;}}
      step(p,b.data(),l,bk);m.sol+="URDL"[bk];
      if(ob>=0){m.pushes++;if(ob!=last)m.changes++;else if(bk!=lk)m.turns++;last=ob;b[ob]=obc;moved.insert(ob);}else m.walk++;
      m.portals+=usedPortal;m.doors+=usedDoor;m.slides+=slid>0;p=op;l=ol;lk=bk;}
    m.score=4.0*m.changes+1.2*m.turns+0.7*m.pushes-0.6*m.walk+1.5*min(m.portals,4)+1.5*min(m.doors,4)+1.0*min(m.slides,8)-6.0*(col.size()-moved.size());return m;}
  bool plain(int c){return !ice[c]&&portal[c]<0&&tgt[c]<0&&door[c]<0&&sw[c]<0;}
  size_t solvable=0;
  M choose(){explore();size_t T=total();vector<u32> cand;map<int,int> reach;int p,b[8],l;
    for(size_t s=0;s<T;s++){if(dist[s]==65535)continue;solvable++;dec(s,p,b,l);if(l||!plain(p))continue;bool ok=true;for(size_t i=0;i<col.size();i++)ok&=plain(b[i]);if(!ok)continue;reach[dist[s]]++;if(dist[s]>=d.lo&&dist[s]<=d.hi)cand.push_back(s);}
    M best;best.score=-1e9;if(cand.empty()){err="no start in band; longest valid start="+to_string(reach.empty()?0:reach.rbegin()->first);return best;}
    mt19937 rng(d.seed*7919+d.id);shuffle(cand.begin(),cand.end(),rng);if(cand.size()>20000)cand.resize(20000);
    for(u32 s:cand){dec(s,p,b,l);M m=trace(p,vector<int>(b,b+col.size()),0);
      if(mech.count("ice")&&!m.slides)continue;if(mech.count("portal")&&!m.portals)continue;if(mech.count("door")&&!m.doors)continue;
      if(m.score>best.score){best=m;dec(s,p,b,l);player=p;start.assign(b,b+col.size());}}
    if(best.sol.empty())err="longest="+to_string(reach.rbegin()->first)+"; mechanic unused in all candidates";return best;}
};
static string J(int x,int y){return "["+to_string(x)+","+to_string(y)+"]";}
int main(int c,char**v){
  ifstream f(v[1]);string out=v[2],world=v[3];int id=atoi(v[4]),only=c>5?atoi(v[5]):0;vector<Def> defs;string line;
  while(getline(f,line)){while(line.size()&&(line.back()=='\r'||line.back()==' '))line.pop_back();
    if(line.rfind("//",0)==0)continue;
    if(line.rfind("== ",0)==0){Def d;d.id=id++;stringstream ss(line.substr(3));string t;while(ss>>t){size_t e=t.find('=');if(e==string::npos){d.name+=(d.name.empty()?"":" ")+t;continue;}string k=t.substr(0,e);int x=atoi(t.c_str()+e+1);
        if(k=="lo")d.lo=x;if(k=="hi")d.hi=x;if(k=="stones")d.stones=x;if(k=="seed")d.seed=x;}defs.push_back(d);continue;}
    if(line.rfind("tip: ",0)==0){defs.back().tip=line.substr(5);continue;}
    if(!line.empty()&&!defs.empty())defs.back().map.push_back(line);}
  atomic<int> next{0};mutex mu;map<int,string> rep;atomic<int> bad{0};
  auto work=[&]{for(;;){int i=next++;if(i>=(int)defs.size())return;if(only&&defs[i].id!=only)continue;auto*l=new L;ostringstream r;r<<defs[i].id<<" "<<defs[i].name<<": ";L::M m;
    bool ok=l->parse(defs[i]);if(ok&&l->total()>90000000){ok=false;l->err="state space too large "+to_string(l->total());}
    if(ok){if(l->player<0)m=l->choose();else{l->explore();if(l->dist[l->enc(l->player,l->start.data(),0)]==65535)l->err="UNSOLVABLE";else m=l->trace(l->player,l->start,0);}ok=l->err.empty();}
    if(!ok){r<<"FAIL "<<l->err<<"\n";bad++;}
    else{int par=m.sol.size();r<<"moves="<<par<<" pushes="<<m.pushes<<" changes="<<m.changes<<" turns="<<m.turns<<" portals="<<m.portals<<" doors="<<m.doors<<" slides="<<m.slides<<" floor="<<l->n<<" "<<m.sol<<"\n";
      auto g=l->d.map;for(auto&x:g)for(auto&ch:x)if(BL.find(ch)!=string::npos||ch=='@')ch='.';
      g[l->cy[l->player]][l->cx[l->player]]='@';for(size_t k=0;k<l->col.size();k++)g[l->cy[l->start[k]]][l->cx[l->start[k]]]=BL[l->col[k]];for(auto&x:g)r<<"    "<<x<<"\n";
      ostringstream o;auto P=[&](int c){return J(l->cx[c],l->cy[c]);};
      o<<"{\n  \"level_id\": "<<l->d.id<<",\n  \"world\": \""<<world<<"\",\n  \"name\": \""<<l->d.name<<"\",\n";if(l->d.tip.size())o<<"  \"tip\": \""<<l->d.tip<<"\",\n";
      o<<"  \"width\": "<<l->w<<",\n  \"height\": "<<l->h<<",\n  \"player\": "<<P(l->player)<<",\n  \"walls\": [";bool z=false;
      for(int y=0;y<l->h;y++)for(int x=0;x<l->w;x++)if(l->d.map[y][x]=='#'){o<<(z?",":"")<<J(x,y);z=true;}
      auto list=[&](const char*k,vector<string> a){if(a.empty())return;o<<",\n  \""<<k<<"\": [";for(size_t q=0;q<a.size();q++)o<<(q?",":"")<<"\n    "<<a[q];o<<"\n  ]";};
      vector<string> B,T,I,PO,S,D;for(size_t k=0;k<l->col.size();k++)B.push_back("{\"position\": "+P(l->start[k])+", \"color\": \""+COL[l->col[k]]+"\"}");
      for(int c=0;c<l->n;c++){if(l->tgt[c]>=0)T.push_back("{\"position\": "+P(c)+", \"color\": \""+COL[l->tgt[c]]+"\"}");if(l->portal[c]>c)PO.push_back("{\"a\": "+P(c)+", \"b\": "+P(l->portal[c])+"}");
        if(l->sw[c]>=0){auto&s=l->sws[l->sw[c]];S.push_back("{\"position\": "+P(c)+", \"group\": "+to_string(s.g)+", \"type\": \""+(s.latch?"latch":"hold")+"\"}");}
        if(l->door[c]>=0)D.push_back("{\"position\": "+P(c)+", \"group\": "+to_string(l->door[c])+"}");}
      o<<"]";list("blocks",B);list("targets",T);string ic;for(int c=0;c<l->n;c++)if(l->ice[c])ic+=(ic.empty()?"":",")+P(c);if(ic.size())o<<",\n  \"ice\": ["<<ic<<"]";
      list("portals",PO);list("switches",S);list("doors",D);o<<",\n  \"mechanics\": [";z=false;for(auto&q:l->mech){o<<(z?", ":"")<<"\""<<q<<"\"";z=true;}
      int t3=par+max(1,par/10),t2=par+max(4,par*6/10);
      o<<"],\n  \"par_moves\": "<<par<<",\n  \"stars\": {\"three\": "<<t3<<", \"two\": "<<t2<<"},\n  \"solution\": \""<<m.sol<<"\"\n}\n";
      char fn[64];snprintf(fn,64,"/%s_%02d.json",world=="daily"?"daily":"level",l->d.id);ofstream(out+fn)<<o.str();}
    {lock_guard<mutex> k(mu);rep[defs[i].id]=r.str();}delete l;}};
  vector<thread> th;for(int i=0;i<4;i++)th.emplace_back(work);for(auto&t:th)t.join();for(auto&r:rep)cout<<r.second;cout<<"failures: "<<bad<<" of "<<defs.size()<<"\n";return bad?1:0;}

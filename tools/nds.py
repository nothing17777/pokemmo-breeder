import struct,sys
def files(p):
    d=open(p,'rb').read()
    fnt,_,fat,fatl=struct.unpack_from('<4I',d,0x40)
    fa=[struct.unpack_from('<2I',d,fat+i*8) for i in range(fatl//8)]
    out={}
    def walk(i,path):
        off,first,_=struct.unpack_from('<IHH',d,fnt+(i&0xfff)*8); q=fnt+off; n=first
        while d[q]:
            l=d[q]; q+=1; name=d[q:q+(l&127)].decode('latin1'); q+=l&127
            if l&128:
                sub,=struct.unpack_from('<H',d,q); q+=2; walk(sub,path+name+'/')
            else: out[path+name]=fa[n]; n+=1
    walk(0xf000,''); return d,out
def narc(b):
    n,=struct.unpack_from('<I',b,0x18); ent=[struct.unpack_from('<2I',b,0x1c+i*8) for i in range(n)]
    p=0x10+struct.unpack_from('<I',b,0x14)[0]; p+=struct.unpack_from('<I',b,p+4)[0]+8
    return [b[p+s:p+e] for s,e in ent]
if __name__=='__main__':
    d,f=files(sys.argv[1]); print(len(f))
    for k in ('a/0/1/6','a/0/1/8','a/0/1/9','a/1/2/3','a/1/2/4'):
        if k in f:
            s,e=f[k]
            try: r=narc(d[s:e]); print(k,len(r),[len(x) for x in r[:5]],[struct.unpack('<%dH'%(len(x)//2),x[:len(x)//2*2])[:14] for x in r[1:3]])
            except Exception as x: print(k,x)

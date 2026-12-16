import re
def parse(t):
    tok=re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')
    st=[[]]
    for m in tok.finditer(t):
        x=m.group(0)
        if x=='(': st.append([])
        elif x==')': l=st.pop(); st[-1].append(l)
        else: st[-1].append(x[1:-1] if x[0]=='"' else x)
    return st[0][0]
def find(l,k): return [c for c in l if isinstance(c,list) and c and c[0]==k]
def one(l,k):
    r=find(l,k); return r[0] if r else None

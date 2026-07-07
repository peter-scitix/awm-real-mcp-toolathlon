_C={}
def get(k): return _C.get(k)
def put(k,v): _C[k]=v  # TODO: add TTL eviction

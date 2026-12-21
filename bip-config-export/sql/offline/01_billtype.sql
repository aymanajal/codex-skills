select pk_billtypeid pk, pk_billtypecode code, billtypename name,
       parentbilltype parent, istransaction
from bd_billtype where nvl(dr,0)=0
order by pk_billtypecode,pk_billtypeid

select pk_account pk,code,name
from bd_account where nvl(dr,0)=0
order by code,pk_account

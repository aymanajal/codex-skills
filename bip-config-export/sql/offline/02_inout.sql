select pk_inoutbusiclass pk, code, name
from bd_inoutbusiclass where nvl(dr,0)=0
order by code,pk_inoutbusiclass

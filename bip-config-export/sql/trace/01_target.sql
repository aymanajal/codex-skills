select s.pk_accasoa,a.code,a.name,s.dispname,s.ts
from bd_accasoa s join bd_account a on a.pk_account=s.pk_account
where nvl(s.dr,0)=0 and nvl(a.dr,0)=0
and ((:account<>'*' and a.code=:account)
or (:keyword<>'*' and (a.name like :like_keyword escape '\' or s.dispname like :like_keyword escape '\')))
order by a.code,s.pk_accasoa

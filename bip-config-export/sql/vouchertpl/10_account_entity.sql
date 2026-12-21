select id,name,displayname,defaulttablename,ts
from md_class
where nvl(dr,0)=0 and lower(defaulttablename) in ('bd_accasoa','bd_account')
order by id

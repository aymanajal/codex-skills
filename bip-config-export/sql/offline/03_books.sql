select pk_setofbook pk,code,name,'SETOFBOOK' kind,'' parent
from org_setofbook where nvl(dr,0)=0
union all
select pk_accountingbook,code,name,'ACCOUNTINGBOOK',pk_setofbook
from org_accountingbook where nvl(dr,0)=0
union all
select pk_org,code,name,'ORG',''
from org_orgs where nvl(dr,0)=0

with type_codes as (
select pk_billtypecode,min(pk_billtypeid) pk_billtypeid,min(billtypename) billtypename,min(parentbilltype) parentbilltype
from bd_billtype where nvl(dr,0)=0 group by pk_billtypecode
)
select t.*, nvl(g.code,t.pk_group) group_code, g.name group_name,
       nvl(sb.code,nvl(ab.code,nvl(o.code,t.pk_org))) book_code,
       nvl(sb.name,nvl(ab.name,o.name)) book_name,
       absb.code acctbook_setofbook_code,
       nvl(bt.pk_billtypecode,t.src_billtype) src_billtype_code, bt.billtypename src_billtype_name,
       bt.parentbilltype parent_billtype,
       nvl(dt.pk_billtypecode,t.des_billtype) des_billtype_code, dt.billtypename des_billtype_name
from fip_transtemplate t
left join org_orgs g on g.pk_org=t.pk_group
left join org_orgs o on o.pk_org=t.pk_org
left join org_setofbook sb on sb.pk_setofbook=t.pk_org
left join org_accountingbook ab on ab.pk_accountingbook=t.pk_org
left join org_setofbook absb on absb.pk_setofbook=ab.pk_setofbook
left join bd_billtype bi on bi.pk_billtypeid=t.src_billtype and nvl(bi.dr,0)=0
left join type_codes bt on bt.pk_billtypecode=nvl(bi.pk_billtypecode,t.src_billtype)
left join bd_billtype di on di.pk_billtypeid=t.des_billtype and nvl(di.dr,0)=0
left join type_codes dt on dt.pk_billtypecode=nvl(di.pk_billtypecode,t.des_billtype)
where nvl(t.dr,0)=0
and (:grp='*' or t.pk_group=:grp or g.code=:grp)
and (:bt='*' or instr(:bt,','||nvl(bt.pk_billtypecode,t.src_billtype)||',')>0 or instr(:bt,','||bt.parentbilltype||',')>0)
and (:org='*' or instr(:org,','||nvl(sb.code,nvl(ab.code,o.code))||',')>0 or instr(:org,','||absb.code||',')>0)
order by t.pk_transtemplate,bt.pk_billtypeid,dt.pk_billtypeid

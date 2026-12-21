with type_codes as (
select pk_billtypecode,min(billtypename) billtypename,min(parentbilltype) parentbilltype
from bd_billtype where nvl(dr,0)=0 group by pk_billtypecode
)
select a.*, t.code template_code, t.name template_name,
       nvl(g.code,a.pk_group) group_code, g.name group_name,
       nvl(sb.code,nvl(ab.code,nvl(o.code,a.pk_org))) book_code,
       nvl(sb.name,nvl(ab.name,o.name)) book_name,
       nvl(bt.pk_billtypecode,a.src_billtype) src_billtype_code, bt.billtypename src_billtype_name
from fip_templateassign a
left join fip_transtemplate t on t.pk_transtemplate=a.pk_transtemplate
left join org_orgs g on g.pk_org=a.pk_group
left join org_orgs o on o.pk_org=a.pk_org
left join org_setofbook sb on sb.pk_setofbook=a.pk_org
left join org_accountingbook ab on ab.pk_accountingbook=a.pk_org
left join bd_billtype bi on bi.pk_billtypeid=a.src_billtype and nvl(bi.dr,0)=0
left join type_codes bt on bt.pk_billtypecode=nvl(bi.pk_billtypecode,a.src_billtype)
where nvl(a.dr,0)=0
and (:grp='*' or a.pk_group=:grp or g.code=:grp)
and (:bt='*' or instr(:bt,','||nvl(bt.pk_billtypecode,a.src_billtype)||',')>0 or instr(:bt,','||bt.parentbilltype||',')>0)
and (:org='*' or instr(:org,','||nvl(sb.code,nvl(ab.code,o.code))||',')>0
     or exists(select 1 from org_setofbook x where x.pk_setofbook=ab.pk_setofbook and instr(:org,','||x.code||',')>0))
order by a.pk_assign

with type_codes as (
select pk_billtypecode,min(parentbilltype) parentbilltype from bd_billtype where nvl(dr,0)=0 group by pk_billtypecode
)
select r.*, mc.name entity_code, mc.displayname entity_name, mc.defaulttablename entity_table
from fip_templaterow r
join fip_transtemplate t on t.pk_transtemplate=r.pk_transtemplate and nvl(t.dr,0)=0
left join md_class mc on mc.id=r.desentity
left join org_orgs g on g.pk_org=t.pk_group
left join org_orgs o on o.pk_org=t.pk_org
left join org_setofbook sb on sb.pk_setofbook=t.pk_org
left join org_accountingbook ab on ab.pk_accountingbook=t.pk_org
left join bd_billtype bi on bi.pk_billtypeid=t.src_billtype and nvl(bi.dr,0)=0
left join type_codes bt on bt.pk_billtypecode=nvl(bi.pk_billtypecode,t.src_billtype)
where nvl(r.dr,0)=0
and (:grp='*' or t.pk_group=:grp or g.code=:grp)
and (:bt='*' or instr(:bt,','||nvl(bt.pk_billtypecode,t.src_billtype)||',')>0 or instr(:bt,','||bt.parentbilltype||',')>0)
and (:org='*' or instr(:org,','||nvl(sb.code,nvl(ab.code,o.code))||',')>0
     or exists(select 1 from org_setofbook x where x.pk_setofbook=ab.pk_setofbook and instr(:org,','||x.code||',')>0))
order by r.pk_transtemplate,r.pk_templaterow

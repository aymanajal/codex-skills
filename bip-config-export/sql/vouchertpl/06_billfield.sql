select h.pk_billtypecode, h.bill_templetname, h.pk_org, h.pk_billtemplet, h.ts header_ts,
 b.itemkey, b.defaultshowname, b.table_code, b.table_name, b.datatype, b.reftype,
 b.metadatarelation,b.metadatapath,b.metadataproperty,b.options,b.showflag,
 b.pk_billtemplet_b,b.ts
from pub_billtemplet h join pub_billtemplet_b b on b.pk_billtemplet=h.pk_billtemplet and nvl(b.dr,0)=0
where nvl(h.dr,0)=0
and exists(select 1 from fip_transtemplate vt
left join bd_billtype vb on vb.pk_billtypeid=vt.src_billtype or vb.pk_billtypecode=vt.src_billtype
where nvl(vt.dr,0)=0 and (h.pk_billtypecode=nvl(vb.pk_billtypecode,vt.src_billtype) or h.pk_billtypecode=vb.parentbilltype))
and (:bt='*' or instr(:bt,','||h.pk_billtypecode||',')>0
or exists(select 1 from bd_billtype bt where instr(:bt,','||bt.pk_billtypecode||',')>0 and bt.parentbilltype=h.pk_billtypecode))
and (:org='*' or h.pk_org in ('~','global00000000000000') or exists(select 1 from org_orgs o where o.pk_org=h.pk_org and instr(:org,','||o.code||',')>0))
order by h.pk_billtypecode,b.itemkey,b.pk_billtemplet_b

select t.code template_code,t.name template_name,t.appcode,t.pagecode,t.pk_org,t.pk_group,t.pk_page_templet,
 (select min(bt.pk_billtypecode) from bd_billtype bt where nvl(bt.dr,0)=0
 and bt.parentbilltype='~' and bt.classname like '<X>%'
 and t.appcode like replace(bt.classname,'<X>','')||'%') base_billtype_code,
 a.code area_code,a.name area_name,a.metaspace,
 p.code fieldcode,p.label,p.datatype,p.itemtype,p.dataval,p.showdataval,
 p.refcode,p.refname,p.metapath,p.pk_form_property,p.ts
from pub_form_property p
join pub_area a on a.pk_area=p.areaid and nvl(a.dr,0)=0
join pub_page_templet t on t.pk_page_templet=a.templetid and nvl(t.dr,0)=0
where nvl(p.dr,0)=0
and (p.code='def2' or p.code in (select distinct replace(substr(bf.entity_attr,instr(bf.entity_attr,'.',-1)+1),'@','') from fip_billfactor bf
where nvl(bf.dr,0)=0
and (:bt='*' or instr(:bt,','||bf.pk_billtype||',')>0
or exists(select 1 from bd_billtype bt where instr(:bt,','||bt.pk_billtypecode||',')>0 and bt.parentbilltype=bf.pk_billtype))))
and (:bt='*' or exists(select 1 from bd_billtype bt where instr(:bt,','||bt.pk_billtypecode||',')>0
and bt.classname like '<X>%' and t.appcode like replace(bt.classname,'<X>','')||'%'))
and (:grp='*' or t.pk_group is null or t.pk_group=:grp
or exists(select 1 from org_orgs g where g.pk_org=t.pk_group and g.code=:grp))
and (a.metaspace like 'arap.%' or a.metaspace like 'erm.%' or a.metaspace like 'cmp.%')
order by t.pk_page_templet,a.code,p.code

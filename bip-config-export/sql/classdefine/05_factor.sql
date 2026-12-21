-- 会计平台影响因素 fip_factor（只读）
select nvl(g.code, f.pk_group) group_code,
       f.pk_systypecode, f.displaycode, f.displayname,
       c.name entity_name, c.displayname entity_displayname, c.defaulttablename entity_table,
       f.refmodelname, f.displaytype, f.displayformula, f.indexid,
       f.pk_factor, f.entityid, f.pk_org, f.ts
  from fip_factor f
  left join md_class c on c.id = f.entityid
  left join org_orgs g on g.pk_org = f.pk_group
 where nvl(f.dr, 0) = 0
   and (:grp = '*' or f.pk_group = :grp or f.pk_group in (select o.pk_org from org_orgs o where o.code = :grp))
   and (:bt = '*' or instr(:bt, ',' || f.pk_systypecode || ',') > 0)
 order by f.pk_systypecode, f.displayname, f.pk_factor

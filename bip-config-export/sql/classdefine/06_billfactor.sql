-- 单据影响因素关联 fip_billfactor：哪个单据类型的哪个属性取作该因素（只读）
select nvl(g.code, bf.pk_group) group_code,
       bf.pk_billtype, bf.pk_systypecode,
       f.displayname factor_name, c.defaulttablename factor_table,
       bf.entity_attr,
       nvl(o.code, bf.pk_org) org_code,
       bf.pk_billfactor, bf.pk_factor, bf.pk_org, bf.ts
  from fip_billfactor bf
  left join fip_factor f on f.pk_factor = bf.pk_factor
  left join md_class c on c.id = f.entityid
  left join org_orgs g on g.pk_org = bf.pk_group
  left join org_orgs o on o.pk_org = bf.pk_org
 where nvl(bf.dr, 0) = 0
   and (:grp = '*' or bf.pk_group = :grp or bf.pk_group in (select x.pk_org from org_orgs x where x.code = :grp))
   and (:bt = '*' or instr(:bt, ',' || bf.pk_billtype || ',') > 0 or instr(:bt, ',' || bf.pk_systypecode || ',') > 0)
 order by bf.pk_systypecode, bf.pk_billtype, f.displayname, bf.entity_attr

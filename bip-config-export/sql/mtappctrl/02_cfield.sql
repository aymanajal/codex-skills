-- 费用申请单控制规则-控制维度 er_mtapp_cfield（只读）。adjust_enable=N 的维度参与刚性匹配
select nvl(o.code, f.pk_org) org_code, o.name org_name,
       case when f.pk_org = f.pk_group then 'GROUP' else 'ORG' end level_kind,
       f.pk_tradetype,
       (select max(t.djlxmc) from er_djlx t where t.djlxbm = f.pk_tradetype and t.pk_group = f.pk_group) tradetype_name,
       f.fieldcode, f.fieldname, f.adjust_enable,
       nvl(g.code, f.pk_group) group_code,
       f.pk_mtapp_cfield, f.pk_org, f.pk_group, f.ts
  from er_mtapp_cfield f
  left join org_orgs o on o.pk_org = f.pk_org
  left join org_orgs g on g.pk_org = f.pk_group
 where nvl(f.dr, 0) = 0
   and (:grp = '*' or f.pk_group = :grp or f.pk_group in (select x.pk_org from org_orgs x where x.code = :grp))
   and (:org = '*' or f.pk_org = f.pk_group or instr(:org, ',' || o.code || ',') > 0)
   and (:bt = '*' or instr(:bt, ',' || f.pk_tradetype || ',') > 0)
 order by f.pk_tradetype, 3, 1, f.fieldcode

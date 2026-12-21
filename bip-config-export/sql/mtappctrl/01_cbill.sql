-- 费用申请单控制规则-控制对象 er_mtapp_cbill（只读）。pk_org=pk_group 为集团级，否则组织级
-- 生效口径（代码 8.3 版）：组织对该申请交易类型有任一记录则只用组织级，否则回退集团级
select nvl(o.code, c.pk_org) org_code, o.name org_name,
       case when c.pk_org = c.pk_group then 'GROUP' else 'ORG' end level_kind,
       c.pk_tradetype,
       (select max(t.djlxmc) from er_djlx t where t.djlxbm = c.pk_tradetype and t.pk_group = c.pk_group) tradetype_name,
       c.src_system, c.src_billtype, c.src_tradetype,
       (select max(t.djlxmc) from er_djlx t where t.djlxbm = c.src_tradetype and t.pk_group = c.pk_group) src_tradetype_name,
       case when c.pk_org <> c.pk_group then '-'
            when exists (select 1 from er_mtapp_cbill x where nvl(x.dr, 0) = 0 and x.pk_org <> x.pk_group
                            and x.pk_group = c.pk_group and x.pk_tradetype = c.pk_tradetype) then 'Y'
            else 'N' end overridden_by_some_org,
       nvl(g.code, c.pk_group) group_code,
       c.pk_mtapp_cbill, c.pk_src_tradetype, c.pk_org, c.pk_group, c.ts
  from er_mtapp_cbill c
  left join org_orgs o on o.pk_org = c.pk_org
  left join org_orgs g on g.pk_org = c.pk_group
 where nvl(c.dr, 0) = 0
   and (:grp = '*' or c.pk_group = :grp or c.pk_group in (select x.pk_org from org_orgs x where x.code = :grp))
   and (:org = '*' or c.pk_org = c.pk_group or instr(:org, ',' || o.code || ',') > 0)
   and (:bt = '*' or instr(:bt, ',' || c.pk_tradetype || ',') > 0 or instr(:bt, ',' || c.src_tradetype || ',') > 0)
 order by c.pk_tradetype, 3, 1, c.src_tradetype

-- 会计平台分类定义 fip_classdefine + 主属性 + 影响因素 + 对照表（只读）
-- pk_org 取值：账簿类型 org_setofbook（集团级）/ 财务核算账簿 org_accountingbook（组织级）/ ~（全局预置）
select nvl(sb.code, nvl(ab.code, nvl(o.code, d.pk_org))) book_code,
       nvl(sb.name, nvl(ab.name, o.name)) book_name,
       case when sb.pk_setofbook is not null then 'SETOFBOOK'
            when ab.pk_accountingbook is not null then 'ACCTBOOK'
            when d.pk_org = '~' then 'GLOBAL'
            when o.pk_org is not null then 'ORG' else 'OTHER' end level_kind,
       absb.code acctbook_setofbook_code,
       d.displaycode, d.displayname,
       mp.displaycode mainprop_code,
       d.src_system, nvl(d.src_billtype, '~') src_billtype, nvl(d.des_system, '~') des_system, d.des_billtype,
       dc.displayname desdoc_class, dc.defaulttablename desdoc_table,
       v.viewcode, v.viewname, nvl(vo.code, v.pk_org) view_org_code,
       d.defaultvalue, d.iscopyfromgroup,
       cf.displayname classfactor_name,
       f1.displayname factor1_name, c1.defaulttablename factor1_table,
       f2.displayname factor2_name, c2.defaulttablename factor2_table,
       f3.displayname factor3_name, c3.defaulttablename factor3_table,
       f4.displayname factor4_name, c4.defaulttablename factor4_table,
       f5.displayname factor5_name, c5.defaulttablename factor5_table,
       f6.displayname factor6_name, f7.displayname factor7_name, f8.displayname factor8_name, f9.displayname factor9_name,
       d.pk_classdef, d.pk_classmainprop, d.pk_classfactor, d.pk_classview, d.pk_org, d.pk_group, d.ts
  from fip_classdefine d
  left join org_setofbook sb on sb.pk_setofbook = d.pk_org
  left join org_accountingbook ab on ab.pk_accountingbook = d.pk_org
  left join org_setofbook absb on absb.pk_setofbook = ab.pk_setofbook
  left join org_orgs o on o.pk_org = d.pk_org
  left join fip_classmainprop mp on mp.pk_classmainprop = d.pk_classmainprop
  left join fip_classfactor cf on cf.pk_classfactor = d.pk_classfactor
  left join md_class dc on dc.id = d.desdoctype
  left join fip_docview v on v.pk_classview = d.pk_classview
  left join org_orgs vo on vo.pk_org = v.pk_org
  left join fip_factor f1 on f1.pk_factor = cf.pk_factor1
  left join md_class c1 on c1.id = f1.entityid
  left join fip_factor f2 on f2.pk_factor = cf.pk_factor2
  left join md_class c2 on c2.id = f2.entityid
  left join fip_factor f3 on f3.pk_factor = cf.pk_factor3
  left join md_class c3 on c3.id = f3.entityid
  left join fip_factor f4 on f4.pk_factor = cf.pk_factor4
  left join md_class c4 on c4.id = f4.entityid
  left join fip_factor f5 on f5.pk_factor = cf.pk_factor5
  left join md_class c5 on c5.id = f5.entityid
  left join fip_factor f6 on f6.pk_factor = cf.pk_factor6
  left join fip_factor f7 on f7.pk_factor = cf.pk_factor7
  left join fip_factor f8 on f8.pk_factor = cf.pk_factor8
  left join fip_factor f9 on f9.pk_factor = cf.pk_factor9
 where nvl(d.dr, 0) = 0
   and (:grp = '*' or d.pk_group = :grp or d.pk_group in (select g.pk_org from org_orgs g where g.code = :grp))
   and (:viewcode = '*' or instr(:viewcode, ',' || d.displaycode || ',') > 0 or instr(:viewcode, ',' || v.viewcode || ',') > 0)
   and (:org = '*' or instr(:org, ',' || nvl(sb.code, nvl(ab.code, o.code)) || ',') > 0 or instr(:org, ',' || absb.code || ',') > 0)
   and (:bt = '*' or instr(:bt, ',' || d.src_system || ',') > 0 or instr(:bt, ',' || d.src_billtype || ',') > 0
        or instr(:bt, ',' || d.des_billtype || ',') > 0)
 order by d.displaycode, 1, d.src_system, d.des_billtype

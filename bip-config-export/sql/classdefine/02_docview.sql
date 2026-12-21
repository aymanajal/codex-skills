-- 对照表头 fip_docview（只读）。pk_org=集团或组织；pk_setorg1=账簿类型（测试库实查）
select nvl(o.code, v.pk_org) org_code, o.name org_name,
       case when v.pk_org = v.pk_group then 'GROUP' else 'ORG' end level_kind,
       nvl(sb.code, nvl(ab.code, v.pk_setorg1)) setorg_code, nvl(sb.name, ab.name) setorg_name,
       v.viewcode, v.viewname,
       dc.displayname desdoc_class, dc.defaulttablename desdoc_table,
       v.des_chart, v.orgtype, v.explanation,
       nvl(lc.n, 0) line_count,
       nvl(rc.n, 0) classdefine_refs,
       v.pk_classview, v.pk_org, v.pk_setorg1, v.desdocid, v.pk_group, v.ts
  from fip_docview v
  left join (select b.pk_classview, count(*) n from fip_docview_b b where nvl(b.dr, 0) = 0 group by b.pk_classview) lc
         on lc.pk_classview = v.pk_classview
  left join (select d.pk_classview, count(*) n from fip_classdefine d where nvl(d.dr, 0) = 0 group by d.pk_classview) rc
         on rc.pk_classview = v.pk_classview
  left join org_orgs o on o.pk_org = v.pk_org
  left join org_setofbook sb on sb.pk_setofbook = v.pk_setorg1
  left join org_accountingbook ab on ab.pk_accountingbook = v.pk_setorg1
  left join md_class dc on dc.id = v.desdocid
 where nvl(v.dr, 0) = 0
   and (:grp = '*' or v.pk_group = :grp or v.pk_group in (select g.pk_org from org_orgs g where g.code = :grp))
   and (:viewcode = '*' or instr(:viewcode, ',' || v.viewcode || ',') > 0
        or exists (select 1 from fip_classdefine d where d.pk_classview = v.pk_classview and instr(:viewcode, ',' || d.displaycode || ',') > 0))
   and (:org = '*' or instr(:org, ',' || o.code || ',') > 0 or instr(:org, ',' || nvl(sb.code, ab.code) || ',') > 0)
 order by v.viewcode, 1, 4

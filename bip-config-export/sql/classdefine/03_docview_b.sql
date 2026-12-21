-- 对照表取值 fip_docview_b（只读）。因素值/目标值的编码名称由脚本用 04_docview_dict 翻译
select nvl(o.code, v.pk_org) org_code,
       nvl(sb.code, nvl(ab.code, v.pk_setorg1)) setorg_code,
       v.viewcode,
       b.indexnumber,
       b.factorvalue1, b.factorvalue2, b.factorvalue3, b.factorvalue4, b.factorvalue5,
       b.factorvalue6, b.factorvalue7, b.factorvalue8, b.factorvalue9,
       b.desdocvalue,
       b.pk_org line_pk_org, b.pk_classview, b.pk_classview_b, b.ts
  from fip_docview v
  join fip_docview_b b on b.pk_classview = v.pk_classview and nvl(b.dr, 0) = 0
  left join org_orgs o on o.pk_org = v.pk_org
  left join org_setofbook sb on sb.pk_setofbook = v.pk_setorg1
  left join org_accountingbook ab on ab.pk_accountingbook = v.pk_setorg1
 where nvl(v.dr, 0) = 0
   and (:grp = '*' or v.pk_group = :grp or v.pk_group in (select g.pk_org from org_orgs g where g.code = :grp))
   and (:viewcode = '*' or instr(:viewcode, ',' || v.viewcode || ',') > 0
        or exists (select 1 from fip_classdefine d where d.pk_classview = v.pk_classview and instr(:viewcode, ',' || d.displaycode || ',') > 0))
   and (:org = '*' or instr(:org, ',' || o.code || ',') > 0 or instr(:org, ',' || nvl(sb.code, ab.code) || ',') > 0)
 order by v.viewcode, 1, 2, b.pk_classview, b.indexnumber

-- 对照表取值与分类默认值中出现的主键 → 编码/名称字典（只读，覆盖常用档案表）
with v as (
  select h.pk_classview from fip_docview h
    left join org_orgs o on o.pk_org = h.pk_org
    left join org_setofbook sb on sb.pk_setofbook = h.pk_setorg1
    left join org_accountingbook ab on ab.pk_accountingbook = h.pk_setorg1
   where nvl(h.dr, 0) = 0
     and (:grp = '*' or h.pk_group = :grp or h.pk_group in (select g.pk_org from org_orgs g where g.code = :grp))
     and (:viewcode = '*' or instr(:viewcode, ',' || h.viewcode || ',') > 0
          or exists (select 1 from fip_classdefine d where d.pk_classview = h.pk_classview and instr(:viewcode, ',' || d.displaycode || ',') > 0))
     and (:org = '*' or instr(:org, ',' || o.code || ',') > 0 or instr(:org, ',' || nvl(sb.code, ab.code) || ',') > 0)
), p as (
  select distinct val from (
    select case n.k when 1 then b.factorvalue1 when 2 then b.factorvalue2 when 3 then b.factorvalue3
                    when 4 then b.factorvalue4 when 5 then b.factorvalue5 when 6 then b.factorvalue6
                    when 7 then b.factorvalue7 when 8 then b.factorvalue8 when 9 then b.factorvalue9
                    else b.desdocvalue end val
      from fip_docview_b b join v on v.pk_classview = b.pk_classview
      cross join (select level k from dual connect by level <= 10) n
     where nvl(b.dr, 0) = 0
    union all
    select d.defaultvalue from fip_classdefine d where nvl(d.dr, 0) = 0
  ) x where val is not null and val <> '~'
)
select p.val pk, 'bd_accasoa' src_table, a.code, a.name, aa.dispname extra from p join bd_accasoa aa on aa.pk_accasoa = p.val join bd_account a on a.pk_account = aa.pk_account
union all select p.val, 'bd_defdoc', d.code, d.name, null from p join bd_defdoc d on d.pk_defdoc = p.val
union all select p.val, 'bd_inoutbusiclass', d.code, d.name, null from p join bd_inoutbusiclass d on d.pk_inoutbusiclass = p.val
union all select p.val, 'org_orgs', d.code, d.name, null from p join org_orgs d on d.pk_org = p.val
union all select p.val, 'org_dept', d.code, d.name, null from p join org_dept d on d.pk_dept = p.val
union all select p.val, 'bd_project', d.project_code, d.project_name, null from p join bd_project d on d.pk_project = p.val
union all select p.val, 'bd_psndoc', d.code, d.name, null from p join bd_psndoc d on d.pk_psndoc = p.val
union all select p.val, 'bd_supplier', d.code, d.name, null from p join bd_supplier d on d.pk_supplier = p.val
union all select p.val, 'bd_customer', d.code, d.name, null from p join bd_customer d on d.pk_customer = p.val
union all select p.val, 'bd_currtype', d.code, d.name, null from p join bd_currtype d on d.pk_currtype = p.val
union all select p.val, 'bd_material', d.code, d.name, null from p join bd_material d on d.pk_material = p.val
union all select p.val, 'bd_marbasclass', d.code, d.name, null from p join bd_marbasclass d on d.pk_marbasclass = p.val
union all select p.val, 'bd_balatype', d.code, d.name, null from p join bd_balatype d on d.pk_balatype = p.val
union all select p.val, 'bd_bankdoc', d.code, d.name, null from p join bd_bankdoc d on d.pk_bankdoc = p.val
union all select p.val, 'bd_bankaccsub', d.code, d.name, null from p join bd_bankaccsub d on d.pk_bankaccsub = p.val
union all select p.val, 'bd_cashflow', d.code, d.name, null from p join bd_cashflow d on d.pk_cashflow = p.val
union all select p.val, 'bd_billtype', d.pk_billtypecode, d.billtypename, null from p join bd_billtype d on d.pk_billtypeid = p.val
union all select p.val, 'bd_busitype', d.busicode, d.businame, null from p join bd_busitype d on d.pk_busitype = p.val
union all select p.val, 'resa_factorasoa', d.factorcode, d.factorname, d.dispname from p join resa_factorasoa d on d.pk_factorasoa = p.val
union all select p.val, 'org_accountingbook', d.code, d.name, null from p join org_accountingbook d on d.pk_accountingbook = p.val

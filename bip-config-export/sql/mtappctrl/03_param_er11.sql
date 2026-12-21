-- 费用申请单控制环节参数 ER11（1=保存 2=审批生效）（只读）
select nvl(o.code, s.pk_org) org_code, o.name org_name,
       s.initcode, s.initname, s.value,
       case s.value when '1' then '保存' when '2' then '审批(生效)' else s.value end value_name,
       s.controlflag, s.editflag,
       s.pk_sysinit, s.pk_org, s.ts
  from pub_sysinit s
  left join org_orgs o on o.pk_org = s.pk_org
 where s.initcode = 'ER11' and nvl(s.dr, 0) = 0
   and (:grp = '*' or o.pk_group = :grp or o.pk_group in (select x.pk_org from org_orgs x where x.code = :grp) or s.pk_org = :grp)
   and (:org = '*' or instr(:org, ',' || o.code || ',') > 0)
 order by 1

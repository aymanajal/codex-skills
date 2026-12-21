-- 转换模板映射明细 pub_vochange_b（只读）。ruletype：1=赋值 2=取来源字段 3=公式（测试库实查）
with h as (
  select v.*,
         coalesce((select max(b.pk_billtypecode) from bd_billtype b where b.pk_billtypeid = v.src_billtype), v.src_billtype) src_bt_code,
         coalesce((select max(b.pk_billtypecode) from bd_billtype b where b.pk_billtypeid = v.dest_billtype), v.dest_billtype) dest_bt_code
    from pub_vochange v
   where nvl(v.dr, 0) = 0
     and (:grp = '*' or v.pk_group in ('global00000000000000', '~') or v.pk_group = :grp
          or v.pk_group in (select o.pk_org from org_orgs o where o.code = :grp))
)
select nvl(g.code, h.pk_group) group_code,
       h.src_bt_code src_billtype_code,
       nvl(h.src_transtype, '~') src_transtype,
       h.dest_bt_code dest_billtype_code,
       nvl(h.dest_transtype, '~') dest_transtype,
       nvl(bt.busicode, h.pk_busitype) busitype_code,
       r.dest_attr,
       r.ruletype,
       case r.ruletype when 1 then '赋值' when 2 then '取来源字段' when 3 then '公式' else '未知' end ruletype_name,
       r.ruledata,
       r.updatedtogroup,
       r.pk_vochange, r.pk_vochange_b, r.ts
  from h
  join pub_vochange_b r on r.pk_vochange = h.pk_vochange and nvl(r.dr, 0) = 0
  left join org_orgs g on g.pk_org = h.pk_group
  left join bd_busitype bt on bt.pk_busitype = h.pk_busitype
 where (:bt = '*' or instr(:bt, ',' || h.src_bt_code || ',') > 0 or instr(:bt, ',' || h.dest_bt_code || ',') > 0
        or instr(:bt, ',' || h.src_transtype || ',') > 0 or instr(:bt, ',' || h.dest_transtype || ',') > 0)
 order by 2, 3, 4, 5, 6, 1, 7

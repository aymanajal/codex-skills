-- 转换模板分单项 pub_vochange_s + pub_vosplititem（只读）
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
       i.billtype split_billtype, i.dest_billtype split_dest_billtype, i.item split_item, i.itemtype, i.ismust,
       s.timespace,
       s.pk_vochange, s.pk_vochange_s, i.pk_vosplititem, s.ts
  from h
  join pub_vochange_s s on s.pk_vochange = h.pk_vochange and nvl(s.dr, 0) = 0
  join pub_vosplititem i on i.pk_vosplititem = s.pk_vosplititem
  left join org_orgs g on g.pk_org = h.pk_group
  left join bd_busitype bt on bt.pk_busitype = h.pk_busitype
 where (:bt = '*' or instr(:bt, ',' || h.src_bt_code || ',') > 0 or instr(:bt, ',' || h.dest_bt_code || ',') > 0
        or instr(:bt, ',' || h.src_transtype || ',') > 0 or instr(:bt, ',' || h.dest_transtype || ',') > 0)
 order by 2, 3, 4, 5, 6, 1, 9

-- 转换模板头 pub_vochange（只读）。参数：:grp 集团 pk/编码或 *；:bt 形如 ,261X,264X-Cxx-006, 或 *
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
       (select max(b.billtypename) from bd_billtype b where b.pk_billtypecode = h.src_bt_code and b.istransaction = 'N') src_billtype_name,
       nvl(h.src_transtype, '~') src_transtype,
       (select max(b.billtypename) from bd_billtype b where b.pk_billtypecode = h.src_transtype and b.istransaction = 'Y') src_transtype_name,
       h.dest_bt_code dest_billtype_code,
       (select max(b.billtypename) from bd_billtype b where b.pk_billtypecode = h.dest_bt_code and b.istransaction = 'N') dest_billtype_name,
       nvl(h.dest_transtype, '~') dest_transtype,
       (select max(b.billtypename) from bd_billtype b where b.pk_billtypecode = h.dest_transtype and b.istransaction = 'Y') dest_transtype_name,
       nvl(bt.busicode, h.pk_busitype) busitype_code,
       bt.businame busitype_name,
       h.src_systype, h.dest_systype,
       h.frontclass, h.backclass, h.reservefrontclass, h.reservebackclass, h.upgradeexclass,
       h.src_appcode, h.src_pagecode, h.src_nodekey, h.src_billui, h.src_qrytemplate, h.src_nccqueryclass,
       (select count(*) from pub_vochange_b b where b.pk_vochange = h.pk_vochange and nvl(b.dr, 0) = 0) rule_count,
       h.src_billtype raw_src_billtype, h.dest_billtype raw_dest_billtype,
       h.pk_group, h.pk_busitype, h.pk_vochange, h.ts
  from h
  left join org_orgs g on g.pk_org = h.pk_group
  left join bd_busitype bt on bt.pk_busitype = h.pk_busitype
 where (:bt = '*' or instr(:bt, ',' || h.src_bt_code || ',') > 0 or instr(:bt, ',' || h.dest_bt_code || ',') > 0
        or instr(:bt, ',' || h.src_transtype || ',') > 0 or instr(:bt, ',' || h.dest_transtype || ',') > 0)
 order by 2, 4, 6, 8, 10, 1

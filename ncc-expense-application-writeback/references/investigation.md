# 只读排查

先获得申请单号 `APP_BILLNO`。下列 SQL 为模板，执行前替换变量。优先让用户在其数据库客户端执行并返回完整结果。

## 1. 申请单表头与明细

先确认申请单主键、每行金额、关闭状态和控制配置。表头与明细不要分开得出总额结论。

```sql
SELECT h.billno AS 申请单号,
       h.pk_mtapp_bill AS 申请单主键,
       h.defitem68 AS 表头扩展字段68,
       h.dr AS 表头删除标志,
       h.close_status AS 表头关闭状态,
       h.orig_amount AS 表头申请金额,
       h.exe_amount AS 表头执行金额,
       h.pre_amount AS 表头预占金额,
       h.rest_amount AS 表头剩余金额,
       h.org_amount AS 表头本币申请金额,
       h.org_exe_amount AS 表头本币执行金额,
       h.org_pre_amount AS 表头本币预占金额,
       h.org_rest_amount AS 表头本币剩余金额,
       d.pk_mtapp_detail AS 明细主键,
       d.rowno AS 明细行号,
       d.dr AS 明细删除标志,
       d.close_status AS 明细关闭状态,
       d.closeman AS 明细关闭人,
       d.closedate AS 明细关闭日期,
       d.orig_amount AS 明细申请金额,
       d.exe_amount AS 明细执行金额,
       d.pre_amount AS 明细预占金额,
       d.rest_amount AS 明细剩余金额,
       d.org_amount AS 明细本币申请金额,
       d.org_exe_amount AS 明细本币执行金额,
       d.org_pre_amount AS 明细本币预占金额,
       d.org_rest_amount AS 明细本币剩余金额
FROM er_mtapp_bill h
LEFT JOIN er_mtapp_detail d
       ON d.pk_mtapp_bill = h.pk_mtapp_bill
      AND d.dr = 0
WHERE h.billno = :APP_BILLNO
  AND h.dr = 0
ORDER BY d.rowno;
```

`close_status` 的解释以当前系统枚举或界面为准；源码校验还会判断 `closeman` 是否为系统用户。不能只看 `close_status` 判断报错原因。

## 2. 按业务单据汇总执行记录

先保留执行记录删除标志，发现异常后再拆分明细，不要默认排除。

```sql
SELECT p.pk_mtapp_detail AS 申请明细主键,
       p.busi_pk AS 占用单据主键,
       b.djbh AS 报销单号,
       j.djbh AS 借款单号,
       COALESCE(b.spzt, j.spzt) AS 审批状态,
       COALESCE(b.dr, j.dr) AS 单据删除标志,
       p.dr AS 执行记录删除标志,
       COUNT(*) AS 执行记录数,
       SUM(NVL(p.exe_amount, 0)) AS 执行净额,
       SUM(NVL(p.pre_amount, 0)) AS 预占净额,
       SUM(NVL(p.org_exe_amount, 0)) AS 本币执行净额,
       SUM(NVL(p.org_pre_amount, 0)) AS 本币预占净额
FROM er_mtapp_pf p
LEFT JOIN er_bxzb b ON b.pk_jkbx = p.busi_pk
LEFT JOIN er_jkzb j ON j.pk_jkbx = p.busi_pk
WHERE p.pk_matterapp IN (
    SELECT pk_mtapp_bill
    FROM er_mtapp_bill
    WHERE billno = :APP_BILLNO
      AND dr = 0
)
GROUP BY p.pk_mtapp_detail,
         p.busi_pk,
         b.djbh,
         j.djbh,
         COALESCE(b.spzt, j.spzt),
         COALESCE(b.dr, j.dr),
         p.dr
ORDER BY p.pk_mtapp_detail, p.busi_pk, p.dr;
```

只有一张报销单但金额不符时，下一步必须列出逐条执行记录。存在借款或其他单据时，分别核实各单据的有效净占用。

## 3. 逐条匹配报销明细

用于发现无对应报销明细的残留记录、拆分回写和金额口径差异。关联方式需结合实际执行记录确认，不要仅凭一条查询判缺失。

```sql
SELECT a.rowno AS 申请明细行号,
       p.pk_mtapp_detail AS 申请明细主键,
       p.busi_pk AS 报销单主键,
       p.busi_detail_pk AS 回写业务明细主键,
       d.pk_busitem AS 匹配报销明细主键,
       d.rowno AS 报销明细行号,
       d.tablecode AS 报销页签,
       d.dr AS 报销明细删除标志,
       d.ybje AS 报销明细金额,
       d.tax_amount AS 税额,
       d.tni_amount AS 不含税金额,
       d.vat_amount AS 含税金额,
       p.exe_amount AS 本条回写执行金额,
       p.pre_amount AS 本条回写预占金额,
       p.org_exe_amount AS 本条本币执行金额,
       p.dr AS 执行记录删除标志
FROM er_mtapp_pf p
LEFT JOIN er_mtapp_detail a
       ON a.pk_mtapp_detail = p.pk_mtapp_detail
LEFT JOIN er_busitem d
       ON d.pk_busitem = p.busi_detail_pk
WHERE p.pk_matterapp IN (
    SELECT pk_mtapp_bill
    FROM er_mtapp_bill
    WHERE billno = :APP_BILLNO
      AND dr = 0
)
ORDER BY a.rowno, p.busi_detail_pk;
```

判读要点：

- `ybje + tax_amount` 与 `vat_amount` 可能相同，回写可能采用含税口径；先核实再比较。
- 同一报销明细出现在多个申请明细时，检查拆分金额之和。
- 无匹配报销明细的记录需结合当前报销单表头、删除状态和修改历史确认，不能只按 NULL 直接删除。
- 将有效执行净额按申请明细汇总，与各币种明细金额逐项比较。

## 4. 借款占用与释放

有借款占用时，先查借款表头，再查冲借款记录，并核对借款剩余金额。

```sql
SELECT pk_jkbx, djbh, ybje, ybye, bbje, bbye, yjye, spzt, dr
FROM er_jkzb
WHERE pk_jkbx = :LOAN_BILL_PK;

SELECT c.pk_bxcontrast AS 冲借款记录主键,
       b.pk_jkbx AS 报销单主键,
       b.djbh AS 报销单号,
       b.spzt AS 报销审批状态,
       b.dr AS 报销删除标志,
       c.dr AS 冲借款记录删除标志,
       c.sxbz AS 冲借款生效标志,
       c.pk_busitem AS 借款明细主键,
       c.pk_finitem AS 报销明细主键,
       c.cjkybje AS 冲借款原币金额,
       c.cjkbbje AS 冲借款本币金额,
       c.cxrq AS 冲销日期
FROM er_bxcontrast c
LEFT JOIN er_bxzb b ON b.pk_jkbx = c.pk_bxd
WHERE c.pk_jkd = :LOAN_BILL_PK
ORDER BY c.cxrq, c.pk_bxcontrast;
```

需要逐笔核对时，以本案例已验证的关联方式连接 `c.pk_bxcontrast = p.busi_detail_pk`。正常情况下，冲借款正数与释放负数金额绝对值一致；不要预先过滤掉异常数据。

```sql
WITH pf AS (
    SELECT busi_detail_pk,
           COUNT(*) AS record_count,
           SUM(NVL(exe_amount, 0)) AS exe_amount,
           SUM(NVL(org_exe_amount, 0)) AS org_exe_amount
    FROM er_mtapp_pf
    WHERE pk_matterapp = :APP_BILL_PK
      AND pk_mtapp_detail = :APP_DETAIL_PK
      AND busi_pk = :LOAN_BILL_PK
    GROUP BY busi_detail_pk
)
SELECT c.pk_bxcontrast,
       b.djbh AS 报销单号,
       c.cjkybje,
       pf.exe_amount,
       NVL(c.cjkybje, 0) + NVL(pf.exe_amount, 0) AS 原币差额,
       c.cjkbbje,
       pf.org_exe_amount,
       NVL(c.cjkbbje, 0) + NVL(pf.org_exe_amount, 0) AS 本币差额,
       NVL(pf.record_count, 0) AS 匹配执行记录数
FROM er_bxcontrast c
LEFT JOIN er_bxzb b ON b.pk_jkbx = c.pk_bxd
LEFT JOIN pf ON pf.busi_detail_pk = c.pk_bxcontrast
WHERE c.pk_jkd = :LOAN_BILL_PK
ORDER BY c.cxrq, c.pk_bxcontrast;
```

若借款执行净额与借款余额一致，而申请明细执行金额为 0，保存冲借款报销可能无法释放占用。

## 5. 报错与源码核对

在 NCC_BE 源码目录中搜索报错或相关逻辑：

```bash
rg -n '待回写的申请单明细行|无法回写|请手工取消关闭' .
rg -n '0201212-0095|writeBackAppVoExePositive|writeBackDetailAppVo|autoClose' \
  erm/src/private/nc/bs/erm/matterappctrl
```

源码可能为 GB18030，乱码时可用：

```bash
iconv -f GB18030 -t UTF-8 <源码文件> | sed -n '<起始行>,<结束行>p'
```

“待回写的申请单明细行已经关闭……”也可能由释放金额未处理完触发，不能据此认定明细手工关闭。结合异常堆栈、当前金额和查询到的执行记录判断。

## 6. 给出结论前检查

- 表头金额是否等于有效明细合计。
- 每条申请明细执行金额、预占金额和余额是否相互一致。
- 执行记录是否能对应有效业务，金额口径是否一致。
- 是否涉及借款释放、已删除明细、历史报销、跨单据分摊或自动关闭。
- 修复后二次报销是否仍受费用项目、控制维度或“只能关联一次”的配置限制。

不确定时明确列出待核实项，不给出“已定位根因”的结论。

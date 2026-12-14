-- 报销单分摊明细刚性对照差异查询
-- 适用前提：申请单明细四个控制维度为
--   assume_dept / defitem77 / defitem79 / pk_iobsclass
-- 报销分摊明细对应字段为
--   assume_dept / defitem19 / defitem13 / pk_iobsclass
-- 其他控制方案需先查 er_mtapp_cfield 与 VO 对照，不能直接套用。
-- 本 SQL 只读。

WITH
params AS (
    /* 传入报销单主键，例如在 SQL*Plus 中 EXEC :BX_PK := '...' */
    SELECT :BX_PK AS bx_pk
    FROM dual
),
share_data AS (
    SELECT
        b.pk_jkbx,
        b.djbh,
        b.djlxbm,
        s.pk_costshare,
        s.pk_cshare_detail,
        s.rowno AS share_rowno,
        s.assume_amount,
        NVL(s.pk_item, b.pk_item) AS app_pk,
        s.pk_mtapp_detail AS linked_app_detail_pk,
        s.assume_dept AS share_dept,
        s.defitem19 AS share_def77,
        s.defitem13 AS share_def79,
        s.pk_iobsclass AS share_iobsclass
    FROM params p
    INNER JOIN er_bxzb b
            ON b.pk_jkbx = p.bx_pk
           AND NVL(b.dr, 0) = 0
    INNER JOIN er_cshare_detail s
            ON s.pk_jkbx = b.pk_jkbx
           AND NVL(s.dr, 0) = 0
),
app_data AS (
    SELECT
        h.pk_mtapp_bill AS app_pk,
        h.billno AS app_billno,
        h.pk_tradetype AS app_tradetype,
        a.pk_mtapp_detail,
        a.rowno AS app_rowno,
        a.assume_dept AS app_dept,
        a.defitem77 AS app_def77,
        a.defitem79 AS app_def79,
        a.pk_iobsclass AS app_iobsclass
    FROM er_mtapp_bill h
    INNER JOIN er_mtapp_detail a
            ON a.pk_mtapp_bill = h.pk_mtapp_bill
           AND NVL(a.dr, 0) = 0
    WHERE NVL(h.dr, 0) = 0
      AND EXISTS (
          SELECT 1
          FROM share_data s
          WHERE s.app_pk = h.pk_mtapp_bill
      )
),
combination_match AS (
    SELECT
        s.pk_cshare_detail,
        COUNT(a.pk_mtapp_detail) AS match_count,
        MIN(a.pk_mtapp_detail) AS candidate_app_detail_pk,
        MIN(a.app_rowno) AS candidate_app_rowno
    FROM share_data s
    LEFT JOIN app_data a
           ON a.app_pk = s.app_pk
          AND DECODE(s.share_dept, a.app_dept, 1, 0) = 1
          AND DECODE(s.share_def77, a.app_def77, 1, 0) = 1
          AND DECODE(s.share_def79, a.app_def79, 1, 0) = 1
          AND DECODE(s.share_iobsclass, a.app_iobsclass, 1, 0) = 1
    GROUP BY s.pk_cshare_detail
),
compared AS (
    SELECT
        s.*,
        h.billno AS app_billno,
        h.pk_tradetype AS app_tradetype,
        a.pk_mtapp_detail AS found_app_detail_pk,
        a.app_rowno,
        a.app_dept,
        a.app_def77,
        a.app_def79,
        a.app_iobsclass,
        m.match_count,
        m.candidate_app_detail_pk,
        m.candidate_app_rowno,
        CASE
            WHEN a.pk_mtapp_detail IS NULL THEN
                '关联申请明细不存在或不属于该申请单'
            ELSE
                NVL(
                    RTRIM(
                        CASE
                            WHEN DECODE(
                                s.share_dept, a.app_dept, 0, 1
                            ) = 1
                            THEN '费用承担部门、'
                        END
                        ||
                        CASE
                            WHEN DECODE(
                                s.share_def77, a.app_def77, 0, 1
                            ) = 1
                            THEN '自定义项77、'
                        END
                        ||
                        CASE
                            WHEN DECODE(
                                s.share_def79, a.app_def79, 0, 1
                            ) = 1
                            THEN '自定义项79、'
                        END
                        ||
                        CASE
                            WHEN DECODE(
                                s.share_iobsclass, a.app_iobsclass, 0, 1
                            ) = 1
                            THEN '收支项目、'
                        END,
                        '、'
                    ),
                    '无'
                )
        END AS diff_fields
    FROM share_data s
    LEFT JOIN er_mtapp_bill h
           ON h.pk_mtapp_bill = s.app_pk
          AND NVL(h.dr, 0) = 0
    LEFT JOIN app_data a
           ON a.app_pk = s.app_pk
          AND a.pk_mtapp_detail = s.linked_app_detail_pk
    LEFT JOIN combination_match m
           ON m.pk_cshare_detail = s.pk_cshare_detail
)
SELECT
    djbh                    AS 报销单号,
    pk_jkbx                 AS 报销单主键,
    djlxbm                  AS 报销交易类型,
    pk_costshare            AS 分摊单主键,
    pk_cshare_detail        AS 分摊明细主键,
    share_rowno             AS 分摊行号,
    assume_amount           AS 分摊金额,

    app_billno              AS 申请单号,
    app_pk                  AS 申请单主键,
    app_tradetype           AS 申请交易类型,
    linked_app_detail_pk    AS 当前关联申请明细主键,
    app_rowno               AS 当前关联申请行号,

    CASE
        WHEN found_app_detail_pk IS NULL
            THEN '关联异常'
        WHEN diff_fields = '无'
            THEN '与关联申请行一致'
        WHEN match_count = 0
            THEN '与关联行不一致且整单无匹配组合'
        ELSE '与关联行不一致但整单有匹配组合'
    END                     AS 检查结果,

    diff_fields             AS 差异字段,
    match_count             AS 整单匹配组合行数,

    CASE WHEN match_count = 1
         THEN candidate_app_detail_pk
    END                     AS 唯一匹配申请明细主键,

    CASE WHEN match_count = 1
         THEN candidate_app_rowno
    END                     AS 唯一匹配申请行号,

    share_dept              AS 分摊承担部门,
    app_dept                AS 关联申请承担部门,

    share_def77             AS 分摊自定义19对应申请77,
    app_def77               AS 关联申请自定义77,

    share_def79             AS 分摊自定义13对应申请79,
    app_def79               AS 关联申请自定义79,

    share_iobsclass         AS 分摊收支项目,
    app_iobsclass           AS 关联申请收支项目
FROM compared
ORDER BY pk_costshare, share_rowno, pk_cshare_detail;
